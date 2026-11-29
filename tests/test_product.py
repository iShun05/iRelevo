import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from claude_team import main, panel, product, repository


class ProductTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.settings = self.root / "providers.json"
        for name, new_value in (("ROOT", self.root), ("CONFIG", self.settings)):
            mocked = patch.object(main, name, new_value)
            mocked.start()
            self.addCleanup(mocked.stop)

    def run_approved(self, plan):
        saved = main.load(plan["id"])
        saved.update(status="approved", approval_ticket="ticket")
        main.save(saved)
        main.worker(saved["id"], "ticket")
        return main.load(saved["id"])

    def test_budget_pauses_before_next_attempt_and_profile_is_reusable(self):
        configured = {name: {"models": {"basic": "small"}, "command": ["/bin/echo"]}
                      for name in ("alpha", "beta")}
        product.write_json(self.settings, {**configured, "claude": {"enabled": False},
                                           "codex": {"enabled": False}, "antigravity": {"enabled": False}})
        panel.settings_changes(main, {"profile": {"key": "test", "label": "Test", "max_tokens": 2250,
                              "reserve_claude": 30, "providers": ["alpha", "beta"]}, "default": "test"})
        self.assertEqual(product.preferences(self.root)["default"], "test")
        plan = main.make_plan("test", [{"id": "first", "prompt": "write", "level": "basic"}])

        def failover(name, *_):
            if name == "alpha":
                raise main.providers.ProviderInterrupted("quota", "draft so far")
            return "done", {"total_tokens": 200}

        with patch.object(main.providers, "execute_adapter", side_effect=failover) as worker:
            saved = self.run_approved(plan)
            self.assertEqual(saved["status"], "paused")
            self.assertEqual(saved["tasks"][0]["provider"], "beta")
            self.assertEqual(worker.call_count, 1)
            saved["max_tokens"] = 5000
            main.save(saved)
            saved = self.run_approved(plan)
            self.assertEqual(saved["status"], "done")
            self.assertIn("draft so far", worker.call_args.args[3])
            self.assertEqual(worker.call_count, 2)
        panel.mutate(main, "/api/feedback", {"id": plan["id"], "task": "first", "feedback": "accepted"})
        self.assertEqual(product.history(self.root)[("beta", "small", "basic")]["accepted"], 1)

    def test_worktree_keeps_base_untouched_until_explicit_integration(self):
        repo = self.root / "example"
        repo.mkdir()
        repository.git(repo, "init", "-b", "main")
        repository.git(repo, "config", "user.name", "Test")
        repository.git(repo, "config", "user.email", "test@localhost")
        file = repo / "example.txt"
        file.write_text("original\n")
        repository.git(repo, "add", "example.txt")
        repository.git(repo, "commit", "-m", "initial")
        project = repository.prepare(self.root, repo, ["example.txt"])
        _, result = repository.stage(project, "demo", "first", project["files"],
                                     json.dumps({"summary": "changed", "changes": {"example.txt": "changed\n"}}), [])
        self.assertIn("+changed", result["diff"])
        self.assertEqual(file.read_text(), "original\n")
        report = repository.verify(project, "demo", "first", ["/bin/cat", "example.txt"])
        self.assertEqual(report["exit_code"], 0)
        self.assertIn("changed", report["output"])
        repository.integrate(project, result["commits"])
        self.assertEqual(file.read_text(), "changed\n")

    def test_only_listed_repository_files_can_be_modified(self):
        with self.assertRaises(ValueError):
            repository.stage({}, "demo", "first", {"allowed.txt": "hello"},
                             json.dumps({"summary": "test", "changes": {"secret.txt": "don't write"}}), [])
