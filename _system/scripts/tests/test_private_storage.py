import copy
import gzip
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import private_storage as store


class Objects:
    def __init__(self):
        self.data = {}

    def put(self, raw):
        identity = store.sha(raw)
        if identity in self.data:
            assert self.data[identity] == raw
        self.data[identity] = raw
        return identity

    def get(self, identity, size):
        raw = self.data.get(identity)
        if raw is not None and (len(raw) != size or store.sha(raw) != identity):
            raise store.StorageError("corrupt stored bytes")
        return raw


class MemoryCatalog:
    def __init__(self):
        self.records = {}

    def fetch(self):
        return "commit"

    def read(self, _):
        return copy.deepcopy(self.records)

    def publish(self, updates, expected):
        for key, value in updates.items():
            if self.records.get(key) != expected.get(key) and self.records.get(key) != value:
                raise store.ConcurrentUpdate(key)
        self.records.update(copy.deepcopy(updates))
        return "commit"


@pytest.mark.parametrize("raw", [b"", b"binary\x00\xff", "Exact original\r\n漢字 ".encode() * 100,
                                   b"a" * 50000, gzip.compress(b"already compressed"), b"PK\x03\x04unchanged ZIP bytes"],
                         ids=["empty", "binary", "unicode-crlf", "compressible", "existing-gzip", "existing-zip"])
def test_exact_byte_roundtrip(raw):
    objects = Objects()
    entry = store.store_bytes(objects, raw)
    assert store.restore_bytes(objects, entry) == raw
    assert entry["sha256"] == store.sha(raw)
    assert entry["bytes"] == len(raw)


def test_lossless_chunk_boundaries_and_streamed_restore(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "MAX_CHUNK_BYTES", 64)
    objects = Objects()
    raw = bytes(range(256)) * 3
    source = tmp_path / "source"
    source.write_bytes(raw)
    entry = store.store_file(objects, source)
    assert len(entry["chunks"]) == 12
    destination = tmp_path / "restored"
    store.restore_file(objects, entry, destination)
    assert destination.read_bytes() == raw
    assert store.restore_bytes(objects, entry) == raw


@pytest.mark.parametrize("path", ["../escape", "/absolute", "a//b", "a/../b", "a\\b", "C:/data", ".git/config",
                                     ".GIT/config", "a/CON.txt", "a/NUL", "a/LPT1.log", "a./b", "a /b", "a\x00b"])
def test_unsafe_paths_fail(path):
    with pytest.raises(store.StorageError):
        store.relative_path(path)


def test_corrupt_stored_bytes_fail_before_restore():
    objects = Objects()
    entry = store.store_bytes(objects, b"original" * 100)
    objects.data[entry["chunks"][0]["stored_sha256"]] = b"different"
    with pytest.raises(store.StorageError):
        store.restore_bytes(objects, entry)


@pytest.mark.parametrize("field,value", [("sha256", "0" * 64), ("bytes", 7), ("encoding", "unknown")])
def test_decoded_chunk_identity_and_codec_fail(field, value):
    objects = Objects()
    entry = store.store_bytes(objects, b"original" * 100)
    entry["chunks"][0][field] = value
    with pytest.raises(store.StorageError):
        store.restore_bytes(objects, entry)


def test_complete_file_identity_is_verified():
    objects = Objects()
    entry = store.store_bytes(objects, b"full file")
    entry["sha256"] = "0" * 64
    with pytest.raises(store.StorageError, match="Complete"):
        store.restore_bytes(objects, entry)


def test_missing_chunk_stays_held():
    objects = Objects()
    entry = store.store_bytes(objects, b"full file")
    objects.data.clear()
    with pytest.raises(store.StorageError, match="missing"):
        store.restore_bytes(objects, entry)


def test_existing_restoration_target_is_never_overwritten(tmp_path):
    objects = Objects()
    entry = store.store_bytes(objects, b"new")
    destination = tmp_path / "existing"
    destination.write_bytes(b"original")
    with pytest.raises(store.StorageError):
        store.restore_file(objects, entry, destination)
    assert destination.read_bytes() == b"original"


def test_incomplete_new_restoration_is_not_registered(tmp_path):
    objects = Objects()
    entry = store.store_bytes(objects, b"new")
    entry["sha256"] = "0" * 64
    destination = tmp_path / "incomplete"
    with pytest.raises(store.StorageError):
        store.restore_file(objects, entry, destination)
    assert not destination.exists()


def test_large_file_requires_streamed_reader(monkeypatch):
    monkeypatch.setattr(store, "MAX_MEMORY_FILE_BYTES", 2)
    objects = Objects()
    entry = store.store_bytes(objects, b"large")
    with pytest.raises(store.StorageError, match="streamed"):
        store.restore_bytes(objects, entry)


def test_object_addressed_private_publication_contains_no_payload_in_catalog():
    objects, catalog = Objects(), MemoryCatalog()
    storage = store.PrivateStorage(config={}, objects=objects, catalog=catalog)
    raw = b"private raw evidence and paid output" * 100
    storage.publish({"valuation-underwriting/packets/" + "a" * 64 + ".json": raw})
    assert b"private raw evidence" not in store.encoded_json(catalog.records)
    assert storage.restore(next(iter(catalog.records))) == raw


def test_missing_existing_objects_cannot_be_claimed_archived():
    objects, catalog = Objects(), MemoryCatalog()
    storage = store.PrivateStorage(config={}, objects=objects, catalog=catalog)
    storage.publish({"evidence/file.json": b"original"})
    objects.data.clear()
    with pytest.raises(store.StorageError):
        storage.publish({"evidence/file.json": b"original"})


def test_immutable_handoff_cannot_be_replaced():
    objects, catalog = Objects(), MemoryCatalog()
    storage = store.PrivateStorage(config={}, objects=objects, catalog=catalog)
    path = "valuation-underwriting/handoffs/" + "a" * 64 + ".json"
    storage.publish({path: b"original approved handoff"})
    with pytest.raises(store.StorageError, match="immutable"):
        storage.publish({path: b"different"})
    assert storage.restore(path) == b"original approved handoff"


def test_changed_expected_pointer_fails_closed():
    objects, catalog = Objects(), MemoryCatalog()
    storage = store.PrivateStorage(config={}, objects=objects, catalog=catalog)
    _, before = storage.snapshot()
    storage.publish({"state/current.json": b"other writer"})
    with pytest.raises(store.ConcurrentUpdate):
        storage.publish({"state/current.json": b"stale writer"}, expected=before)
    assert storage.restore("state/current.json") == b"other writer"


def ledger(*rows):
    return b"".join(json.dumps(row).encode() + b"\r\n" for row in rows)


def test_ledger_extension_preserves_exact_incoming_bytes():
    a, b = {"status": "unknown", "timestamp": "2026-11-01"}, {"status": "reserved", "timestamp": "2026-11-02"}
    assert store.merge_ledger(ledger(a), ledger(a, b)) == ledger(a, b)


def test_ledger_older_copy_never_erases_events():
    a, b = {"status": "unknown"}, {"status": "pending"}
    assert store.merge_ledger(ledger(a, b), ledger(a)) == ledger(a, b)


def test_ledger_union_keeps_original_order_values_and_duplicate_history():
    a, b, c = {"status": "unknown"}, {"status": "reserved"}, {"status": "completed"}
    rows = [json.loads(x) for x in store.merge_ledger(ledger(a, a, b), ledger(a, c)).splitlines()]
    assert rows == [a, a, b, c]


def test_materialization_is_create_only_and_path_bounded(tmp_path):
    objects, catalog = Objects(), MemoryCatalog()
    storage = store.PrivateStorage(config={}, objects=objects, catalog=catalog)
    storage.publish({"packets/verified.json": b"exact"})
    out = store.ensure_private_file(tmp_path, "packets/verified.json", storage=storage)
    assert out.read_bytes() == b"exact"
    out.write_bytes(b"existing local bytes")
    store.ensure_private_file(tmp_path, "packets/verified.json", storage=storage)
    assert out.read_bytes() == b"existing local bytes"


@pytest.fixture
def mac_home(tmp_path, monkeypatch):
    for name in ("CLOUDFLARE_API_TOKEN", "APPDATA", "XDG_CONFIG_HOME", "WRANGLER_JS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    # Windows Path.home() uses USERPROFILE rather than HOME. Never fall through
    # to a developer's real Wrangler session while testing a fake Mac login.
    monkeypatch.setattr(store.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(store, "ROOT", tmp_path)
    return tmp_path


def wrangler_login(home, token, expires):
    path = home / "Library/Preferences/.wrangler/config/default.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'oauth_token = "{token}"\nexpiration_time = "{expires}"\n')
    return path


def test_a_mac_wrangler_login_is_reused(mac_home):
    wrangler_login(mac_home, "mac-session", "2999-01-01T00:00:00.000Z")
    assert store.cloudflare_token() == "mac-session"


def test_an_expired_wrangler_login_is_refreshed_by_wrangler_itself(mac_home, monkeypatch):
    session = wrangler_login(mac_home, "stale", "2000-01-01T00:00:00.000Z")
    script = mac_home / "wrangler.js"
    script.write_text("")
    monkeypatch.setenv("WRANGLER_JS", str(script))
    calls = []

    def refresh_token(command, **options):
        calls.append(command)
        assert options['capture_output'] is True
        assert options['timeout'] == 120
        wrangler_login(mac_home, "fresh", "2999-01-01T00:00:00.000Z")

    monkeypatch.setattr(store.subprocess, "run", refresh_token)
    assert store.cloudflare_token() == "fresh"
    assert calls == [["node", str(script), "auth", "token", "--json"]]
    assert "fresh" in session.read_text()


def test_a_login_that_cannot_be_refreshed_is_not_used(mac_home, monkeypatch):
    wrangler_login(mac_home, "stale", "2000-01-01T00:00:00.000Z")
    monkeypatch.setattr(store.shutil, "which", lambda name: None)
    with pytest.raises(store.StorageError, match="expired"):
        store.cloudflare_token()


def test_still_valid_wrangler_session_survives_a_declined_proactive_refresh(mac_home, monkeypatch):
    from datetime import datetime, timedelta, timezone
    expires=(datetime.now(timezone.utc)+timedelta(minutes=1)).isoformat()
    wrangler_login(mac_home,'still-valid',expires)
    monkeypatch.setattr(store,'_refresh_wrangler_session',lambda:None)
    assert store.cloudflare_token()=='still-valid'


def test_public_catalog_is_rejected(tmp_path):
    config = {"catalog_repository": "magis-capital-partners/research-catalog", "catalog_repository_id": 1}
    catalog = store.Catalog(config, tmp_path / "catalog.git")
    result = subprocess.CompletedProcess([], 0, b'{"id":1,"private":false}', b"")
    with patch.object(subprocess, "run", return_value=result), pytest.raises(store.StorageError, match="privacy"):
        catalog.assert_private()


def test_real_git_catalog_preserves_nonoverlapping_changes_and_rejects_conflicts(tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    work = tmp_path / "work"
    subprocess.run(["git", "clone", str(remote), str(work)], check=True, capture_output=True)
    for args in (("config", "user.name", "Test"), ("config", "user.email", "test@example.invalid"),
                 ("checkout", "-b", "main")):
        subprocess.run(["git", "-C", str(work), *args], check=True, capture_output=True)
    (work / "README").write_text("metadata only")
    for args in (("add", "README"), ("commit", "-m", "initial"), ("push", "origin", "main")):
        subprocess.run(["git", "-C", str(work), *args], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(remote), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    config = {"catalog_repository": "magis-capital-partners/research-catalog", "catalog_repository_id": 1}
    first, second = store.Catalog(config, tmp_path / "one.git"), store.Catalog(config, tmp_path / "two.git")
    for catalog in (first, second):
        catalog.url = str(remote)
        monkeypatch.setattr(catalog, "assert_private", lambda: None)
    original = first.read(first.fetch())
    a = {"sha256": "a" * 64, "bytes": 0, "chunks": []}
    b = {"sha256": "b" * 64, "bytes": 0, "chunks": []}
    # An additional index entry fits only when shards use compact JSON.
    # Include the non-index metadata in both the budget and the assertion.
    compact = json.dumps({"one.json": a}, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    with monkeypatch.context() as limits:
        limits.setattr(store, "MAX_CATALOG_BYTES", len(b"metadata only") + len(compact))
        first.publish({"one.json": a}, original)
        assert first.read(first.fetch()) == {"one.json": a}
    published = first.fetch()
    assert first.publish({}, {}, compact=True) == published
    second.publish({"two.json": b}, original)
    assert second.read(second.fetch()) == {"one.json": a, "two.json": b}
    with pytest.raises(store.ConcurrentUpdate):
        second.publish({"one.json": b}, original)


@pytest.fixture
def git_catalog(tmp_path, monkeypatch):
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    for args in (("init", "--bare", str(remote)), ("clone", str(remote), str(work)),
                 ("-C", str(work), "checkout", "-b", "main"),
                 ("-C", str(work), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                  "commit", "--allow-empty", "-m", "initial"),
                 ("-C", str(work), "push", "origin", "main"),
                 ("-C", str(remote), "symbolic-ref", "HEAD", "refs/heads/main")):
        subprocess.run(["git", *args], check=True, capture_output=True)
    catalog = store.Catalog({"catalog_repository": "magis-capital-partners/research-catalog",
                             "catalog_repository_id": 1}, tmp_path / "catalog.git")
    catalog.url = str(remote)
    monkeypatch.setattr(catalog, "assert_private", lambda: None)
    return catalog


def shard_of(relative):
    return "index/" + store.sha(relative.encode())[:2] + ".json"


def written(catalog, commit):
    """The exact shard bytes of one catalog revision."""
    # Git archive would otherwise apply this machine's line-ending setting.
    raw = store.run_git(catalog.directory, "-c", "core.autocrlf=false", "archive", "--format=tar", commit,
                        "index/").stdout
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        return {item.name: archive.extractfile(item).read() for item in archive if item.isfile()}


def stored_entry(identity):
    return {"sha256": identity, "bytes": 3, "chunks": [{"sha256": identity, "bytes": 3, "stored_sha256": "d" * 64,
                                                        "stored_bytes": 3, "encoding": "raw"}]}


def long_form(records):
    """Every shard exactly as code from before the short form writes it."""
    shards = {}
    for relative, entry in records.items():
        shards.setdefault(shard_of(relative), {})[relative] = entry
    return {name: (json.dumps(values, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            for name, values in shards.items()}


def test_short_entries_are_off_until_every_copy_reads_them(git_catalog):
    assert store.WRITE_SHORT_ENTRIES is False
    identities = [store.sha(str(i).encode()) for i in range(4)]
    records = {"dashboard-private/objects/" + i: stored_entry(i) for i in identities}
    records["state/current.json"] = stored_entry(identities[0])
    commit = git_catalog.publish(records, {})
    assert written(git_catalog, commit) == long_form(records)
    assert git_catalog.read(commit) == records


def test_short_and_long_shards_read_back_identically(git_catalog, monkeypatch):
    identities = [store.sha(str(i).encode()) for i in range(12)]
    records = {"dashboard-private/objects/" + i: stored_entry(i) for i in identities}
    records["state/current.json"] = stored_entry(identities[0])
    before = written(git_catalog, git_catalog.publish(records, {}))
    # The new file shares a shard with an existing record, which must survive its rewrite.
    neighbour = next(iter(records))
    identity = next(i for i in (store.sha(str(n).encode()) for n in range(100, 100000))
                    if shard_of("dashboard-private/objects/" + i) == shard_of(neighbour))
    path = "dashboard-private/objects/" + identity
    monkeypatch.setattr(store, "WRITE_SHORT_ENTRIES", True)
    commit = git_catalog.publish({path: stored_entry(identity)}, records)
    after = written(git_catalog, commit)
    assert {name for name in after if after[name] != before.get(name)} == {shard_of(path)}
    rewritten = json.loads(after[shard_of(path)])
    assert {path, neighbour} <= set(rewritten)
    assert all("sha256" not in rewritten[name] and "sha256" not in rewritten[name]["chunks"][0]
               for name in (path, neighbour))
    everything = {**records, path: stored_entry(identity)}
    assert git_catalog.read(commit) == everything
    # With writing off the reader still accepts both forms, and a write to the
    # short shard puts its entries back in the long form.
    monkeypatch.setattr(store, "WRITE_SHORT_ENTRIES", False)
    assert git_catalog.read(commit) == everything
    changed = {**stored_entry(identity), "git_mode": "100644"}
    commit = git_catalog.publish({path: changed}, everything)
    everything[path] = changed
    assert git_catalog.read(commit) == everything
    assert written(git_catalog, commit) == long_form(everything)


def test_publication_warns_at_eighty_percent_of_the_budget(git_catalog, monkeypatch, capsys):
    record = {"secret-name.json": stored_entry("a" * 64)}
    size = sum(map(len, long_form(record).values()))
    limit = -(-size * 5 // 4)  # The smallest limit that this size is within 80% of.
    monkeypatch.setattr(store, "MAX_CATALOG_BYTES", limit + 1)
    git_catalog.publish(record, {})
    quiet = capsys.readouterr()
    assert quiet.err.splitlines() == [f"Private catalog: {size} of {limit + 1} bytes, 1 records"]
    monkeypatch.setattr(store, "MAX_CATALOG_BYTES", size * 5 // 4)
    git_catalog.publish({"secret-name.json": stored_entry("b" * 64)}, record)
    loud = capsys.readouterr()
    text = f"{size} of {size * 5 // 4} bytes, 1 records"
    assert loud.err.splitlines() == ["Private catalog: " + text,
                                     "::warning::Private catalog is at or over 80% of its limit: " + text]
    assert loud.out == ""


def test_catalog_past_the_former_limit_publishes_and_reads(git_catalog):
    # One padded record in each shard, together larger than the former 100 MiB limit.
    records, shards = {}, set()
    for i in range(100000):
        relative = f"filler/{i}.json"
        if shard_of(relative) not in shards:
            shards.add(shard_of(relative))
            records[relative] = {"sha256": "a" * 64, "bytes": 0, "chunks": [], "padding": "x" * 430_000}
        if len(shards) == 256:
            break
    commit = git_catalog.publish(records, {})
    assert 100 * 1024 * 1024 < sum(map(len, long_form(records).values())) < store.MAX_CATALOG_BYTES
    assert git_catalog.read(commit) == records


def test_index_entries_drop_only_what_can_be_restored():
    one, other, stored = "a" * 64, "b" * 64, "c" * 64
    chunk = {"sha256": one, "bytes": 5, "stored_sha256": stored, "stored_bytes": 4, "encoding": "packed-gzip",
             "packed_offset": 7, "packed_bytes": 2}
    short = {k: v for k, v in chunk.items() if k not in ("sha256", "bytes")}
    entry = {"sha256": one, "bytes": 5, "chunks": [chunk]}
    before = copy.deepcopy(entry)
    addressed = "dashboard-private/objects/" + one
    assert store.index_entry(addressed, entry) == {"bytes": 5, "chunks": [short]}
    assert store.index_entry("source/" + one + ".zip", entry) == {"bytes": 5, "chunks": [short]}
    assert store.index_entry("state/current.json", entry) == {"sha256": one, "bytes": 5, "chunks": [short]}
    # A path that names another hash, several chunks and an empty file keep their own fields.
    cases = [(addressed, entry), ("source/" + one + ".zip", entry), ("state/current.json", entry),
             ("dashboard-private/objects/" + other, entry),
             (addressed, {**entry, "chunks": [chunk, chunk]}),
             (addressed, {**entry, "chunks": [{**chunk, "sha256": other}]}),
             (addressed, {**entry, "chunks": [{**chunk, "bytes": 6}]}),
             (addressed, {"sha256": one, "bytes": 0, "chunks": [], "git_blob": "d" * 40})]
    for path, value in cases:
        assert store.full_entry(path, store.index_entry(path, value)) == value
        assert store.full_entry(path, value) == value  # Shards written before this form.
    assert entry == before


def test_real_ledger_control_is_append_only(tmp_path, monkeypatch):
    remote=tmp_path/'remote.git'
    work=tmp_path/'work'
    subprocess.run(['git','init','--bare',str(remote)],check=True,capture_output=True)
    subprocess.run(['git','clone',str(remote),str(work)],check=True,capture_output=True)
    for args in [('config','user.name','Test'),('config','user.email','test@example.invalid'),('checkout','-b','main')]:
        subprocess.run(['git','-C',str(work),*args],check=True,capture_output=True)
    (work/'README').write_text('metadata only')
    for args in [('add','README'),('commit','-m','baseline'),('push','origin','main')]:
        subprocess.run(['git','-C',str(work),*args],check=True,capture_output=True)
    subprocess.run(['git','-C',str(remote),'symbolic-ref','HEAD','refs/heads/main'],check=True)
    catalog=store.Catalog({'catalog_repository':'magis-capital-partners/research-catalog'},tmp_path/'catalog.git')
    catalog.url=str(remote)
    monkeypatch.setattr(catalog,'assert_private',lambda:None)
    old=ledger({'status':'unknown'},{'status':'reserved'})
    new=old+ledger({'status':'completed'})
    catalog.publish({}, {}, control_files={'control/admission-ledger.jsonl':old})
    head=catalog.publish({}, {}, control_files={'control/admission-ledger.jsonl':new})
    assert store.run_git(catalog.directory,'show',head+':control/admission-ledger.jsonl').stdout==new
    with pytest.raises(store.StorageError,match='lose or reorder'):
        catalog.publish({}, {}, control_files={'control/admission-ledger.jsonl':ledger({'status':'completed'})})

def test_catalog_measures_pinned_metadata_when_history_exceeds_limit(tmp_path, monkeypatch):
    catalog = store.Catalog({"catalog_repository": "owner/catalog", "catalog_repository_id": 1},
                            tmp_path / "catalog.git")
    commit = "e" * 40
    metadata = {"id": 1, "private": True, "size": store.MAX_FULL_FETCH_BYTES // 1024 + 1}
    ref = {"object": {"type": "commit", "sha": commit}}
    shard = {"path": "index/ab.json", "type": "blob", "mode": "100644", "size": 40}
    control = {**shard, "path": "control/admission-ledger.jsonl", "size": 60}
    snapshot = {"truncated": False, "tree": [shard, control]}
    monkeypatch.setattr(store, "MAX_CATALOG_BYTES", 100)

    def responses(*objects):
        return [subprocess.CompletedProcess([], 0, json.dumps(obj).encode(), b"") for obj in objects]

    with patch.object(subprocess, "run", side_effect=responses(metadata, ref, snapshot)) as api:
        assert catalog.assert_private() == commit
        assert api.call_args.args[0][-1].endswith("git/trees/" + commit + "?recursive=1")
    for invalid in ({"truncated": True, "tree": [shard]}, {}, {"truncated": False, "tree": []},
                    {"truncated": False, "tree": [shard, {**control, "size": 61}]},
                    {"truncated": False, "tree": [{**shard, "mode": "120000"}]},
                    {"truncated": False, "tree": [{**shard, "size": -1}]},
                    {"truncated": False, "tree": [{**shard, "path": "data/report.pdf"}]}):
        with patch.object(subprocess, "run", side_effect=responses(metadata, ref, invalid)), pytest.raises(store.StorageError):
            catalog.assert_private()


@pytest.mark.parametrize("shard_bytes,accepted", [(424_000, True), (819_200, True), (819_201, False)],
                         ids=["past-the-former-100-MiB-limit", "exactly-at-the-limit", "one-byte-per-shard-over"])
def test_reader_inventory_uses_the_same_total_limit_as_the_writer(tmp_path, shard_bytes, accepted):
    catalog = store.Catalog({"catalog_repository": "owner/catalog", "catalog_repository_id": 1},
                            tmp_path / "catalog.git")
    commit = "e" * 40
    tree = [{"path": f"index/{i:02x}.json", "type": "blob", "mode": "100644", "size": shard_bytes} for i in range(256)]
    replies = [subprocess.CompletedProcess([], 0, json.dumps(value).encode(), b"") for value in (
        {"id": 1, "private": True, "size": store.MAX_FULL_FETCH_BYTES // 1024 + 1},
        {"object": {"type": "commit", "sha": commit}}, {"truncated": False, "tree": tree})]
    with patch.object(subprocess, "run", side_effect=replies):
        if accepted:
            assert catalog.assert_private() == commit
        else:
            with pytest.raises(store.StorageError, match="budget"):
                catalog.assert_private()


def test_total_limit_is_reached_before_the_largest_shard_is_full():
    # Measured 2026-12-27 over 242,169 records: the largest shard is 1.135
    # times the mean. Past this bound, writes would fail on one shard instead.
    assert store.MAX_CATALOG_BYTES * 1.135 < 256 * store.MAX_METADATA_BYTES


def test_pinned_catalog_fetch_and_over_budget_write(tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(remote), str(work)], check=True, capture_output=True)
    def git(*args):
        return subprocess.check_output(["git", "-C", str(work), *args], stderr=subprocess.PIPE).decode().strip()
    git("checkout", "-b", "main")
    for text in ("first", "second"):
        (work / "README.md").write_text(text)
        git("add", "README.md")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", text)
        git("push", "origin", "main")
        if text == "first":
            first = git("rev-parse", "HEAD")
    catalog = store.Catalog({"catalog_repository": "owner/catalog"}, tmp_path / "catalog.git")
    catalog.url = str(remote)
    monkeypatch.setattr(catalog, "assert_private", lambda: first)
    assert catalog.fetch() == first
    monkeypatch.setattr(catalog, "assert_private", lambda: git("rev-parse", "HEAD"))
    monkeypatch.setattr(store, "MAX_CATALOG_BYTES", 80)
    before = git("ls-remote", "origin", "refs/heads/main")
    with pytest.raises(store.StorageError, match="budget"):
        catalog.publish({"one.json": {"sha256": "a" * 64, "bytes": 0, "chunks": []}}, {})
    assert git("ls-remote", "origin", "refs/heads/main") == before
