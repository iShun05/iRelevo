import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


REPOSITORY = Path(__file__).resolve().parents[1]
ADAPTER = """\
import json
from pathlib import Path
import sys
import time

root, provider = Path(sys.argv[1]), sys.argv[2]
request = json.load(sys.stdin)
prompt = request["prompt"]
with (root / (provider + ".log")).open("a") as log:
    log.write(json.dumps(request) + "\\n")
if "Tu tarea: collect-" in prompt:
    (root / (provider + ".started")).touch()
    peer = "beta" if provider == "alpha" else "alpha"
    deadline = time.monotonic() + 4
    while not (root / (peer + ".started")).exists():
        if time.monotonic() >= deadline:
            sys.exit(3)
        time.sleep(0.02)
if "Tu tarea: collect-beta" in prompt and (root / "reject-beta").exists():
    sys.exit(4)
if "Tu tarea: join" in prompt:
    assert "result-alpha" in prompt and "result-beta" in prompt
print(json.dumps({"answer": "result-" + provider, "usage": {"input_tokens": 23}}))
"""


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="claude-team-test-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.environment = dict(os.environ, CLAUDE_TEAM_HOME=str(self.root))
        adapter = self.root / "adapter.py"
        adapter.write_text(ADAPTER)
        sdk = {
            provider: {
                "command": [sys.executable, str(adapter), str(self.root), provider],
                "models": {"basic": provider + "-economy", "critical": provider + "-frontier"},
            }
            for provider in ("alpha", "beta")
        }
        for name in ("claude", "codex", "antigravity"):
            sdk[name] = {"enabled": False}
        (self.root / "providers.json").write_text(json.dumps(sdk))

    def cli(self, *arguments, stdin=None):
        result = subprocess.run(
            [sys.executable, "server.py", *arguments],
            input=stdin, text=True, capture_output=True, cwd=REPOSITORY,
            env=self.environment, check=True, timeout=15,
        )
        return json.loads(result.stdout) if result.stdout else None

    def tool(self, name, arguments):
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        return self.cli("mcp", stdin=json.dumps(message) + "\n")["result"]

    def wait_for(self, plan_path, status):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            plan = json.loads(plan_path.read_text())
            if plan["status"] == status:
                return plan
            time.sleep(0.05)
        self.fail(f"Expected {status}, last recorded plan was {plan}")

    def test_approved_plan_runs_in_parallel_and_resumes_only_unfinished_work(self):
        marker = self.root / "reject-beta"
        marker.touch()
        response = self.tool("team_plan", {
            "goal": "deliver the joined result",
            "failover": False,
            "tasks": [
                {"id": "first", "prompt": "collect-alpha", "level": "basic"},
                {"id": "second", "prompt": "collect-beta", "level": "basic"},
                {"id": "join", "prompt": "join", "level": "critical", "depends_on": ["first", "second"]},
            ],
        })
        self.assertFalse(response.get("isError"))
        paths = list(self.root.glob("*.json"))
        paths.remove(self.root / "providers.json")
        self.assertEqual(len(paths), 1)
        plan_path = paths[0]
        planned = self.wait_for(plan_path, "awaiting_approval")
        self.assertEqual([task["provider"] for task in planned["tasks"][:2]], ["alpha", "beta"])
        self.assertTrue(planned["tasks"][2]["model"].endswith("-frontier"))
        self.assertFalse(list(self.root.glob("*.log")))

        self.cli("approve", planned["id"])
        paused = self.wait_for(plan_path, "paused")
        self.assertEqual([task["status"] for task in paused["tasks"]], ["done", "failed", "pending"])
        self.assertEqual(paused["tasks"][0]["usage"], {"input_tokens": 23})

        marker.unlink()
        self.cli("approve", planned["id"])
        complete = self.wait_for(plan_path, "done")
        self.assertTrue(all(task["status"] == "done" for task in complete["tasks"]))
        requests = [json.loads(line) for logfile in self.root.glob("*.log")
                    for line in logfile.read_text().splitlines()]
        self.assertEqual(sum("Tu tarea: collect-alpha" in request["prompt"] for request in requests), 1)
        self.assertEqual(sum("Tu tarea: collect-beta" in request["prompt"] for request in requests), 2)
        self.assertEqual(sum("Tu tarea: join" in request["prompt"] for request in requests), 1)

    def test_invalid_dependency_does_not_create_dossier(self):
        response = self.tool("team_plan", {
            "goal": "reject a cycle",
            "tasks": [
                {"id": "one", "prompt": "one", "level": "basic", "depends_on": ["one"]},
            ],
        })
        self.assertTrue(response["isError"])
        self.assertEqual(list(self.root.glob("*.json")), [self.root / "providers.json"])


if __name__ == "__main__":
    unittest.main()
