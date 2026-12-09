#!/usr/bin/env python3
"""Exercise the actual gate shell with successful, failed, skipped and unrequested dependencies."""
import itertools
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / 'workflows/cluster-test.yml'


class ClusterTestGate(unittest.TestCase):
    def decide(self, **results):
        """Run the gate's decision shell and return the reported commit status state."""
        gate = yaml.safe_load(WORKFLOW.read_text())['jobs']['cluster-test-gate']
        with tempfile.NamedTemporaryFile('r') as output:
            env = dict(os.environ, GITHUB_OUTPUT=output.name, **results)
            subprocess.run(['bash', '-e', '-c', gate['steps'][0]['run']], env=env, capture_output=True, check=True)
            return dict(line.split('=', 1) for line in output.read().splitlines())['state']

    def test_gate_requires_every_dependency_to_succeed(self):
        jobs = yaml.safe_load(WORKFLOW.read_text())['jobs']
        gate = jobs['cluster-test-gate']
        self.assertIn('always()', gate['if'])
        self.assertEqual(set(gate['needs']), {'changes', 'create-kubrix-installer-image', 'create-cluster'})
        self.assertEqual(gate['permissions'], {'statuses': 'write', 'pull-requests': 'write'})
        for requested, results in itertools.product(['true', 'false', ''],
                                                    itertools.product(['success', 'failure', 'cancelled', 'skipped', ''], repeat=3)):
            with self.subTest(requested=requested, results=results):
                state = self.decide(TEST_REQUIRED='true', REQUESTED=requested, CHANGES_RESULT=results[0],
                                    BUILD_RESULT=results[1], CLUSTER_RESULT=results[2])
                if results == ('success',) * 3:
                    expected = 'success'
                elif results[0] == 'success' and requested != 'true':
                    expected = 'pending'
                else:
                    expected = 'failure'
                self.assertEqual(state, expected)

    def test_irrelevant_changes_need_no_cluster_run(self):
        for required, changes in itertools.product(['false', 'true', ''], ['success', 'failure', 'skipped']):
            with self.subTest(required=required, changes=changes):
                state = self.decide(TEST_REQUIRED=required, REQUESTED='false', CHANGES_RESULT=changes,
                                    BUILD_RESULT='skipped', CLUSTER_RESULT='skipped')
                if changes != 'success' or required == '':
                    expected = 'failure'
                else:
                    expected = 'success' if required == 'false' else 'pending'
                self.assertEqual(state, expected)

    def test_gate_reports_status_and_fails_only_on_failure(self):
        steps = yaml.safe_load(WORKFLOW.read_text())['jobs']['cluster-test-gate']['steps']
        self.assertIn('context="Cluster Test Gate"', steps[1]['run'])
        self.assertEqual(steps[-1]['if'], "${{ steps.decide.outputs.state == 'failure' }}")
        self.assertIn('exit 1', steps[-1]['run'])

    def test_label_removed_after_requested_run_except_automated(self):
        workflow = yaml.safe_load(WORKFLOW.read_text())
        request = next(step for step in workflow['jobs']['changes']['steps'] if step.get('id') == 'request')
        self.assertIn("core.setOutput('automated'", request['with']['script'])
        step = workflow['jobs']['cluster-test-gate']['steps'][2]
        self.assertIn('always()', step['if'])
        self.assertIn("needs.changes.outputs.requested == 'true'", step['if'])
        self.assertIn("needs.changes.outputs.automated != 'true'", step['if'])
        self.assertIn('labels/run-cluster-tests', step['run'])

    def test_required_paths_match_original_trigger(self):
        workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
        filter_step = next(step for step in workflow['jobs']['changes']['steps'] if step.get('id') == 'filter')
        filters = yaml.safe_load(filter_step['with']['filters'])
        self.assertEqual(filters['clusterTestRequired'], workflow['on']['push']['paths'])

    def test_request_policy(self):
        expression = yaml.safe_load(WORKFLOW.read_text())['jobs']['changes']['steps'][2]['if']
        expression = expression.replace('&&', ' and ').replace('||', ' or ')
        expression = expression.replace('github.event.pull_request.labels.*.name', 'labels')
        for author, labels, action, added_label in itertools.product(
            ['renovate[bot]', 'human'], [[], ['run-cluster-tests']],
            ['opened', 'reopened', 'synchronize', 'labeled'],
            ['run-cluster-tests', 'unrelated'],
        ):
            with self.subTest(author=author, labels=labels, action=action, added_label=added_label):
                github = SimpleNamespace(repository='suxess-it/kubriX', event_name='pull_request', event=SimpleNamespace(
                    action=action, label=SimpleNamespace(name=added_label),
                    pull_request=SimpleNamespace(user=SimpleNamespace(login=author))))
                actual = eval('(' + expression + ')', {'__builtins__': {}}, {
                    'github': github, 'labels': labels, 'contains': lambda values, value: value in values})
                expected = (added_label == 'run-cluster-tests' if action == 'labeled' else
                            author == 'renovate[bot]' and 'run-cluster-tests' in labels)
                self.assertEqual(actual, expected)

    def test_prime_sync_request_policy(self):
        expression = yaml.safe_load(WORKFLOW.read_text())['jobs']['changes']['steps'][2]['if']
        expression = expression.replace('&&', ' and ').replace('||', ' or ')
        expression = expression.replace('github.event.pull_request.labels.*.name', 'labels')
        for repo, author, branch, labels, action in itertools.product(
            ['suxess-it/kubriX-prime', 'suxess-it/kubriX'],
            ['kubrix-ci-sync[bot]', 'human'], ['sync-upstream-pr-123', 'backport-pr-123'],
            [[], ['run-cluster-tests'], ['run-cluster-tests', 'upstream-sync'],
             ['run-cluster-tests', 'upstream-sync', 'automerge']],
            ['opened', 'reopened', 'synchronize', 'labeled'],
        ):
            with self.subTest(repo=repo, author=author, branch=branch, labels=labels, action=action):
                github = SimpleNamespace(repository=repo, event_name='pull_request', event=SimpleNamespace(
                    action=action, label=SimpleNamespace(name='unrelated'),
                    pull_request=SimpleNamespace(user=SimpleNamespace(login=author), head=SimpleNamespace(ref=branch))))
                actual = eval('(' + expression + ')', {'__builtins__': {}}, {
                    'github': github, 'labels': labels, 'contains': lambda values, value: value in values,
                    'startsWith': lambda value, prefix: value.startswith(prefix)})
                expected = (repo == 'suxess-it/kubriX-prime' and author == 'kubrix-ci-sync[bot]' and
                            branch == 'sync-upstream-pr-123' and action != 'labeled' and
                            all(label in labels for label in ['run-cluster-tests', 'upstream-sync', 'automerge']))
                self.assertEqual(actual, expected)

    def test_empty_target_matrix_cannot_satisfy_gate(self):
        workflow = yaml.safe_load(WORKFLOW.read_text())
        jobs = workflow['jobs']
        self.assertIn("needs.changes.outputs.targets != '[]'", jobs['create-cluster']['if'])
        # Unrelated labels must neither emit a skipped required check nor cancel an active test run.
        self.assertIn('github.event.label.name', jobs['cluster-test-gate']['name'])
        self.assertIn('github.run_id', workflow['concurrency']['group'])


if __name__ == '__main__':
    unittest.main()

