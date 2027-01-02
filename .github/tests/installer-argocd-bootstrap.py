#!/usr/bin/env python3
"""Exercise the actual bootstrap Helm command without a cluster or registry."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class ArgoCDBootstrap(unittest.TestCase):
    def run_bootstrap(self, chart):
        source = Path("install-platform.sh").read_text()
        block = source.split("# create argocd with helm chart", 1)[1]
        block = block.split("# we add the repo inside", 1)[0].split("\n", 1)[1]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            chart_path = root / "platform-apps/charts/argocd/Chart.yaml"
            chart_path.parent.mkdir(parents=True)
            if chart is not None:
                chart_path.write_text(chart)
            helm = root / "helm"
            helm.write_text("""#!/usr/bin/env python3
import json, sys
with open("helm-calls", "a") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\\n")
""")
            helm.chmod(0o755)
            result = subprocess.run(
                ["bash", "-c", 'set -Eeuo pipefail\n'
                 'fail() { echo "$1" >&2; exit 1; }\n' + block],
                cwd=root, env=dict(os.environ, PATH=directory + ":" + os.environ["PATH"]),
                capture_output=True, text=True)
            log = root / "helm-calls"
            calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
            return result, calls

    def test_oci_version_and_repository_from_selected_checkout(self):
        result, calls = self.run_bootstrap("""dependencies:
  - name: unrelated
    version: 1.0.0
    repository: https://example.com/other
  - name: argo-cd
    version: 10.99.1
    repository: oci://example.com/charts
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [[
            "upgrade", "--install", "sx-argocd", "oci://example.com/charts/argo-cd",
            "--version", "10.99.1", "--namespace", "argocd", "--create-namespace",
            "-f", "bootstrap-argocd-values.yaml", "--wait",
        ]])

    def test_legacy_http_repository_and_release_version(self):
        result, calls = self.run_bootstrap("""dependencies:
  - name: argo-cd
    version: 8.2.3
    repository: https://example.com/helm
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [[
            "upgrade", "--install", "sx-argocd", "argo-cd", "--repo",
            "https://example.com/helm", "--version", "8.2.3", "--namespace",
            "argocd", "--create-namespace", "-f", "bootstrap-argocd-values.yaml", "--wait",
        ]])

    def test_missing_or_invalid_dependency_fails_without_helm(self):
        for chart in (
            None,
            "dependencies: []",
            "dependencies: [{name: argo-cd, repository: 'oci://example.com/charts'}]",
            "dependencies: [{name: argo-cd, version: 10.99.1}]",
            "dependencies: [{name: argo-cd, version: '*', repository: 'oci://example.com/charts'}]",
            "dependencies: [{name: argo-cd, version: 10.99.1, repository: bad}]",
            """dependencies:
  - {name: argo-cd, version: 10.99.1, repository: 'oci://example.com/charts'}
  - {name: argo-cd, version: 10.99.2, repository: 'oci://example.com/charts'}
""",
        ):
            with self.subTest(chart=chart):
                result, calls = self.run_bootstrap(chart)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
