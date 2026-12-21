#!/usr/bin/env python3
"""Exercise the actual gate shell with successful, failed, skipped and unrequested dependencies."""
import itertools
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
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
        self.assertEqual(set(gate['needs']), {'changes', 'create-kubrix-installer-image', 'create-cluster', 'target-chart-helm-unittest'})
        self.assertEqual(gate['permissions'], {'statuses': 'write', 'pull-requests': 'write'})
        for requested, results in itertools.product(['true', 'false', ''],
                                                    itertools.product(['success', 'failure', 'cancelled', 'skipped', ''], repeat=4)):
            with self.subTest(requested=requested, results=results):
                state = self.decide(TEST_REQUIRED='true', REQUESTED=requested, CHANGES_RESULT=results[0],
                                    BUILD_RESULT=results[1], CLUSTER_RESULT=results[2], TARGET_CHART_UNITTEST_RESULT=results[3])
                # the target chart unittest is skipped when the target chart did not change
                unittest_ok = results[3] in ('success', 'skipped')
                if results[:3] == ('success',) * 3 and unittest_ok:
                    expected = 'success'
                elif results[0] == 'success' and unittest_ok and requested != 'true':
                    expected = 'pending'
                else:
                    expected = 'failure'
                self.assertEqual(state, expected)

    def test_irrelevant_changes_need_no_cluster_run(self):
        for required, changes, unittest_result in itertools.product(['false', 'true', ''], ['success', 'failure', 'skipped'],
                                                                     ['success', 'failure', 'skipped']):
            with self.subTest(required=required, changes=changes, unittest_result=unittest_result):
                state = self.decide(TEST_REQUIRED=required, REQUESTED='false', CHANGES_RESULT=changes,
                                    BUILD_RESULT='skipped', CLUSTER_RESULT='skipped', TARGET_CHART_UNITTEST_RESULT=unittest_result)
                if changes != 'success' or unittest_result == 'failure':
                    expected = 'failure'
                elif required == '':
                    expected = 'failure'
                else:
                    expected = 'success' if required == 'false' else 'pending'
                self.assertEqual(state, expected)

    def test_gate_reports_status_and_fails_only_on_failure(self):
        steps = yaml.safe_load(WORKFLOW.read_text())['jobs']['cluster-test-gate']['steps']
        self.assertIn('context="Cluster Test Gate"', steps[1]['run'])
        self.assertEqual(steps[-1]['if'], "${{ steps.decide.outputs.state == 'failure' || "
                                          "(env.FORK == 'true' && steps.decide.outputs.state == 'pending') }}")
        self.assertIn('exit 1', steps[-1]['run'])

    def test_fork_job_is_the_gate(self):
        gate = yaml.safe_load(WORKFLOW.read_text())['jobs']['cluster-test-gate']
        self.assertIn("'Cluster Test Gate'", gate['name'])
        self.assertIn('head.repo.full_name != github.repository', gate['env']['FORK'])
        self.assertEqual(gate['steps'][1]['if'], "${{ env.FORK != 'true' }}")

    def test_label_removed_after_requested_run_except_automated(self):
        workflow = yaml.safe_load(WORKFLOW.read_text())
        request = next(step for step in workflow['jobs']['changes']['steps'] if step.get('id') == 'request')
        self.assertIn("core.setOutput('automated'", request['with']['script'])
        step = workflow['jobs']['cluster-test-gate']['steps'][2]
        self.assertIn('always()', step['if'])
        self.assertIn("needs.changes.outputs.requested == 'true'", step['if'])
        self.assertIn("needs.changes.outputs.automated != 'true'", step['if'])
        self.assertIn('labels/run-cluster-tests', step['run'])
        self.assertIn('--jq .head.sha', step['run'])

    def test_required_paths_match_original_trigger(self):
        workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
        filter_step = next(step for step in workflow['jobs']['changes']['steps'] if step.get('id') == 'filter')
        filters = yaml.safe_load(filter_step['with']['filters'])
        self.assertEqual(filters['clusterTestRequired'], workflow['on']['push']['paths'])

    def request_script(self):
        step = next(step for step in yaml.safe_load(WORKFLOW.read_text())['jobs']['changes']['steps']
                    if step.get('id') == 'request')
        self.assertEqual(step['env']['RUN_ATTEMPT'], '${{ github.run_attempt }}')
        return ' '.join(step['with']['script'].split())

    def test_request_outside_pr_and_on_stale_revision(self):
        script = self.request_script()
        self.assertIn("if (!pr) { core.setOutput('requested', 'true'); return; }", script)
        self.assertIn("if (current.state !== 'open' || current.head.sha !== pr.head.sha) { core.setFailed(", script)

    def test_request_policy(self):
        # The label router re-runs the PR workflow, so a request is the current label plus a re-run attempt.
        script = self.request_script()
        self.assertIn("const labels = current.labels.map(label => label.name);", script)
        self.assertIn("const automated = current.user.login === 'renovate[bot]' || syncBot;", script)
        self.assertIn("const requested = labels.includes('run-cluster-tests') && "
                      "(Number(process.env.RUN_ATTEMPT) > 1 || automated);", script)

    def test_prime_sync_request_policy(self):
        self.assertIn("const syncBot = context.repo.owner === 'suxess-it' && "
                      "context.repo.repo === 'kubriX-prime' && "
                      "current.user.login === 'kubrix-ci-sync[bot]' && "
                      "current.head.ref.startsWith('sync-upstream-pr-') && "
                      "labels.includes('upstream-sync') && labels.includes('automerge');", self.request_script())

    def test_empty_target_matrix_cannot_satisfy_gate(self):
        workflow = yaml.safe_load(WORKFLOW.read_text())
        jobs = workflow['jobs']
        self.assertIn("needs.changes.outputs.targets != '[]'", jobs['create-cluster']['if'])
        # Labels are routed by request-cluster-tests.yml: no label event starts or cancels this workflow,
        # and only run-cluster-tests re-runs it.
        self.assertNotIn('labeled', workflow[True]['pull_request']['types'])
        router = yaml.safe_load((WORKFLOW.parent / 'request-cluster-tests.yml').read_text())
        self.assertEqual(router[True]['pull_request_target']['types'], ['labeled'])
        self.assertEqual(router['jobs']['request']['if'], "github.event.label.name == 'run-cluster-tests'")


if __name__ == '__main__':
    unittest.main()

