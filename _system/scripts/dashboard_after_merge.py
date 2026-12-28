"""Queue the deploys a bot merge cannot start: the dashboard and the ops watchdog."""
from __future__ import annotations

import argparse
import json
import re
import subprocess

# deploy-ops-watchdog.yml listens for this event. A bot merge is a push made with GITHUB_TOKEN, which starts no
# workflow, so the watchdog's push trigger never fires for it: three watchdog changes merged that way in October
# 2026 reached Cloudflare only when a person merged the next one, in December.
WATCHDOG_EVENT = 'ops-watchdog-release'
WATCHDOG_WORKFLOW = '.github/workflows/deploy-ops-watchdog.yml'


def release_targets(paths: list[str]) -> dict:
    return {'dashboard': any(path.startswith('dashboard/') or
                             path == '_system/scripts/validate_dashboard_data.py' for path in paths),
            'ops_watchdog': any(path.startswith('ops-watchdog/') or path == WATCHDOG_WORKFLOW for path in paths)}


def dispatch_release(repo: str, pr: int, run=subprocess.run) -> dict:
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo) or pr <= 0:
        raise ValueError('Invalid release repository or PR')

    def gh(*args: str, payload=None):
        result = run(['gh', 'api', *args], input=None if payload is None else json.dumps(payload),
                     text=True, capture_output=True, check=True, timeout=60)
        return json.loads(result.stdout) if result.stdout.strip() else None

    metadata = gh(f'repos/{repo}/pulls/{pr}')
    commit = metadata.get('merge_commit_sha') or ''
    if not metadata.get('merged') or not re.fullmatch(r'[a-f0-9]{40}', commit):
        raise ValueError('Refusing to release an unmerged or unidentified PR')
    pages = gh('--paginate', '--slurp', f'repos/{repo}/pulls/{pr}/files?per_page=100')
    if not isinstance(pages, list) or any(not isinstance(page, list) for page in pages):
        raise ValueError('Malformed release file inventory')
    paths = [entry['filename'] for page in pages for entry in page]
    if len(paths) > 3000 or any(not isinstance(path, str) for path in paths):
        raise ValueError('Release inventory exceeds its bound')
    targets = release_targets(paths)
    if not any(targets.values()):
        return {'status': 'not_applicable', 'pr': pr}
    requests = {
        'dashboard': (f'repos/{repo}/actions/workflows/dashboard-pages.yml/dispatches', {
            'ref': 'main', 'inputs': {'reason': f'Post-merge dashboard release for PR {pr} ({commit})', 'd1_full_resync': False},
        }),
        'ops_watchdog': (f'repos/{repo}/dispatches', {
            'event_type': WATCHDOG_EVENT, 'client_payload': {'pr': pr, 'merged_commit': commit},
        }),
    }
    # Each target is asked for on its own: one refused request must not leave the other deploy unasked.
    failure = None
    for target, (endpoint, payload) in requests.items():
        if not targets[target]:
            continue
        try:
            gh('--method', 'POST', endpoint, '--input', '-', payload=payload)
        except subprocess.CalledProcessError as error:
            failure = failure or error
    if failure is not None:
        raise failure
    return {'status': 'deployment_dispatched_not_yet_verified', 'pr': pr, 'merged_commit': commit, 'targets': targets}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--pr', type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(dispatch_release(args.repo, args.pr)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
