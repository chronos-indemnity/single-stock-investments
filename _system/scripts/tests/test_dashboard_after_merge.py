import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard_after_merge import WATCHDOG_EVENT, WATCHDOG_WORKFLOW, dispatch_release, release_targets


class Release(unittest.TestCase):
    def fake(self, paths, merged=True, fail=False):
        calls = []

        def run(args, **kwargs):
            calls.append((args, kwargs))
            if '--method' in args:
                if fail:
                    raise subprocess.CalledProcessError(1, args)
                return SimpleNamespace(stdout='')
            if '--paginate' in args:
                return SimpleNamespace(stdout=json.dumps([[{'filename': p} for p in page] for page in paths]))
            return SimpleNamespace(stdout=json.dumps({'merged': merged, 'merge_commit_sha': 'a' * 40}))

        return calls, run

    def test_unmerged_or_unrelated_pr_never_dispatches(self):
        calls, run = self.fake([['README.md']])
        self.assertEqual(dispatch_release('owner/repo', 123, run)['status'], 'not_applicable')
        self.assertFalse(any('--method' in args for args, _ in calls))
        calls, run = self.fake([['dashboard/index.html']], merged=False)
        with self.assertRaisesRegex(ValueError, 'unmerged'):
            dispatch_release('owner/repo', 123, run)
        self.assertEqual(len(calls), 1)

    def test_dispatch_failure_is_visible_and_does_not_report_a_release(self):
        _, run = self.fake([['dashboard/index.html']], fail=True)
        with self.assertRaises(subprocess.CalledProcessError):
            dispatch_release('owner/repo', 123, run)

    def test_frontend_only_change_starts_the_dashboard_without_a_collector_event(self):
        calls, run = self.fake([['dashboard/reverse-split-shadow.js']])
        result = dispatch_release('owner/repo', 123, run)
        posts = [(args, kwargs) for args, kwargs in calls if '--method' in args]
        self.assertEqual(len(posts), 1)
        self.assertIn('repos/owner/repo/actions/workflows/dashboard-pages.yml/dispatches', posts[0][0])
        self.assertEqual(result['targets'], {'dashboard': True, 'ops_watchdog': False})
        self.assertFalse(json.loads(posts[0][1]['input'])['inputs']['d1_full_resync'])

    def test_watchdog_change_asks_for_its_deploy_and_not_the_dashboards(self):
        # A bot merge is a push made with GITHUB_TOKEN, which starts no workflow, so the watchdog's own push
        # trigger never fires for it. The event is the only thing that deploys a bot-merged watchdog change.
        for path in ('ops-watchdog/src/checks.js', WATCHDOG_WORKFLOW):
            calls, run = self.fake([[path]])
            result = dispatch_release('owner/repo', 123, run)
            posts = [(args, kwargs) for args, kwargs in calls if '--method' in args]
            self.assertEqual(len(posts), 1, path)
            self.assertIn('repos/owner/repo/dispatches', posts[0][0])
            self.assertEqual(json.loads(posts[0][1]['input']),
                             {'event_type': WATCHDOG_EVENT, 'client_payload': {'pr': 123, 'merged_commit': 'a' * 40}})
            self.assertEqual(result['targets'], {'dashboard': False, 'ops_watchdog': True})
        self.assertEqual(release_targets(['docs/ops-watchdog/notes.md', 'ops-watchdog.md']),
                         {'dashboard': False, 'ops_watchdog': False})

    def test_a_change_to_both_asks_for_both_and_one_refusal_does_not_skip_the_other(self):
        both = [['dashboard/index.html'], ['ops-watchdog/wrangler.toml']]
        calls, run = self.fake(both)
        self.assertEqual(dispatch_release('owner/repo', 123, run)['targets'], {'dashboard': True, 'ops_watchdog': True})
        self.assertEqual(sum('--method' in args for args, _ in calls), 2)
        calls, run = self.fake(both, fail=True)
        with self.assertRaises(subprocess.CalledProcessError):
            dispatch_release('owner/repo', 123, run)
        self.assertEqual(sum('--method' in args for args, _ in calls), 2)

    def test_the_watchdog_deploy_listens_for_the_event_and_the_release_job_may_send_it(self):
        root = Path(__file__).resolve().parents[3]
        deploy = yaml.load((root / WATCHDOG_WORKFLOW).read_text(encoding='utf8'), Loader=yaml.BaseLoader)
        self.assertEqual(deploy['on']['repository_dispatch']['types'], [WATCHDOG_EVENT])
        self.assertNotIn('workflow_dispatch', deploy['on'])
        # The event deploys the default branch, which is what the merge just updated: no ref is taken from it.
        for job in deploy['jobs'].values():
            for step in job['steps']:
                self.assertNotIn('ref', step.get('with', {}), step)
        merge = yaml.load((root / '.github/workflows/marvin-pr-automerge.yml').read_text(encoding='utf8'), Loader=yaml.BaseLoader)
        # Sending a repository event needs contents: write on the job's token.
        self.assertEqual(merge['jobs']['release-dashboard']['permissions']['contents'], 'write')

    def test_post_merge_release_explicitly_handles_skipped_optional_ancestor_jobs(self):
        root = Path(__file__).resolve().parents[3]
        workflow = yaml.load((root / '.github/workflows/marvin-pr-automerge.yml').read_text(encoding='utf8'), Loader=yaml.BaseLoader)
        condition = workflow['jobs']['release-dashboard']['if']
        # An explicit status check is required: implicit success() includes skipped ancestors.
        self.assertIn('!cancelled()', condition)
        self.assertIn("needs.merge.result == 'success'", condition)
        self.assertIn("needs.merge.outputs.merged == 'true'", condition)


if __name__ == '__main__':
    unittest.main()
