"""Offline install tests. Run with python3 -m unittest discover -s tests."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from scripts import harness

ROOT = harness.ROOT


class InstallerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="codex home ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.profile = self.home / ".codex"
        self.cfg = self.profile / "config.toml"
        self.env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}

    def invoke(self, *args, script="install.sh", success=True):
        proc = subprocess.run([ROOT / script, *args], env=self.env, cwd=self.home,
                              text=True, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode == 0, success, proc.stdout + proc.stderr)

    def test_preview_install_and_repeat(self):
        self.invoke("--skip-caveman", "--dry-run")
        self.assertFalse(self.profile.exists())
        self.invoke("--skip-caveman")
        self.assertTrue((self.profile / "AGENTS.md").samefile(ROOT / "AGENTS.md"))
        for skill in (ROOT / "skills").iterdir():
            self.assertTrue((self.profile / "skills" / skill.name).samefile(skill))
        initial = self.cfg.stat().st_mtime_ns
        self.invoke("--skip-caveman")
        self.invoke("--skip-caveman", script="scripts/verify.sh")
        self.assertEqual(self.cfg.stat().st_mtime_ns, initial)
        self.assertEqual(len(list((self.profile / "backups").iterdir())), 1)
        self.assertFalse((self.home / ".caveman").exists())

    def test_merge_and_backup(self):
        skill = self.profile / "skills/vibecode-memory"
        skill.mkdir(parents=True)
        (skill / "notes").write_text("local edits")
        (self.profile / "AGENTS.md").write_text("my instructions")
        other = self.profile / "skills/unrelated"
        other.mkdir()
        original = ('# machine\nmodel = "local"\napproval_policy = "untrusted"\n'
                    '[tui] # mine\nstatus_line_use_colors = false\n'
                    '[mcp_servers.other]\ncommand = "echo"\n')
        self.cfg.write_text(original)
        self.invoke("--skip-caveman")
        data = tomllib.loads(self.cfg.read_text())
        self.assertEqual(data["model"], "local")
        self.assertEqual(data["approval_policy"], "untrusted")
        self.assertFalse(data["tui"]["status_line_use_colors"])
        self.assertIn("status_line", data["tui"])
        self.assertEqual(data["mcp_servers"]["other"], {"command": "echo"})
        self.assertIn("# machine", self.cfg.read_text())
        self.assertTrue(other.is_dir())
        saved, = (self.profile / "backups").iterdir()
        self.assertEqual((saved / "config.toml").read_text(), original)
        self.assertEqual((saved / "AGENTS.md").read_text(), "my instructions")
        self.assertEqual((saved / "skills/vibecode-memory/notes").read_text(), "local edits")

    def test_invalid_config(self):
        self.profile.mkdir()
        self.cfg.write_text("[unclosed")
        self.invoke("--skip-caveman", success=False)
        self.assertEqual(self.cfg.read_text(), "[unclosed")
        self.assertFalse((self.profile / "AGENTS.md").exists())

    def test_rollback_restores_existing_files_and_links(self):
        self.profile.mkdir()
        agents = self.profile / "AGENTS.md"
        agents.symlink_to("old-instructions")
        self.cfg.write_text("original")
        self.cfg.chmod(0o640)
        hooks = self.profile / "hooks.json"
        with patch.object(harness, "CODEX", self.profile):
            with self.assertRaisesRegex(ValueError, "failed check"):
                with harness.backup([self.cfg, hooks], [(agents, ROOT / "AGENTS.md")]):
                    self.cfg.write_text("changed")
                    self.cfg.chmod(0o600)
                    hooks.write_text("{}")
                    raise ValueError("failed check")
        self.assertEqual(self.cfg.read_text(), "original")
        self.assertEqual(self.cfg.stat().st_mode & 0o777, 0o640)
        self.assertEqual(agents.readlink(), Path("old-instructions"))
        self.assertFalse(hooks.exists())

    def test_preserve_edit_during_verification(self):
        self.profile.mkdir()
        self.cfg.write_text("original")
        with patch.object(harness, "CODEX", self.profile):
            with self.assertRaisesRegex(ValueError, "failed check"):
                with harness.backup([self.cfg], []) as written:
                    self.cfg.write_text("merged")
                    written[self.cfg] = self.cfg.read_text()
                    self.cfg.write_text("concurrent change")
                    raise ValueError("failed check")
        self.assertEqual(self.cfg.read_text(), "concurrent change")

    def test_local_subscription_and_mcp_required(self):
        gateway = "http://127.0.0.1:8787"
        provider = {"base_url": gateway + "/chatgpt", "requires_openai_auth": True}
        mcp = {"command": "caveman-mcp"}
        settings = {"model_provider": "caveman", "model_providers": {"caveman": provider},
                    "mcp_servers": {"caveman": mcp}}
        with patch.dict(os.environ, {"CAVE_GATEWAY_URL": gateway}):
            harness.check_route(settings)
            provider["base_url"] = gateway + "/w/codex"
            with self.assertRaisesRegex(ValueError, "ChatGPT route"):
                harness.check_route(settings)
            provider["base_url"] = gateway + "/chatgpt"
            mcp["enabled"] = False
            with self.assertRaisesRegex(ValueError, "MCP server"):
                harness.check_route(settings)

    def test_provider_conflicts_stop_before_writes(self):
        self.profile.mkdir()
        (self.profile / "auth.json").write_text('{"tokens":{"account_id":"test"}}')
        pending = self.home / ".caveman/integrations/.pending-codex.json"
        pending.parent.mkdir(parents=True)
        with patch.multiple(harness, CODEX=self.profile, PENDING=pending,
                            JOURNAL=self.home / "journal", MARKER=self.home / "marker"), \
                patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            harness.check_provider({})
            with self.assertRaisesRegex(ValueError, "Existing provider"):
                harness.check_provider({"model_provider": "other"})
            with patch.dict(os.environ, {"OPENAI_API_KEY": "test"}):
                with self.assertRaisesRegex(ValueError, "API billing"):
                    harness.check_provider({})
            pending.touch()
            with self.assertRaisesRegex(ValueError, "Unfinished"):
                harness.check_provider({})
        self.assertFalse(self.cfg.exists())

    def test_repair_only_intact_caveman_sections(self):
        root = 'model_provider = "caveman"'
        block = ('# >>> caveman:native-tables\n[model_providers.caveman]\nname = "Caveman"\n\n'
                 '[mcp_servers.caveman]\ncommand = "caveman-mcp"\n# <<< caveman:native-tables')
        journal = self.home / "codex.json"
        owned = dict(root_block=root, tables_block=block)
        journal.write_text(json.dumps({"operations": [{"kind": "codex-config", "owned": owned}]}))
        mixed = root + "\n" + block.replace("[mcp_servers.", "[hooks.state]\n\n[mcp_servers.")
        mixed = mixed.replace("# <<<", '[tui]\nstatus_line = ["model"]\n# <<<')
        with patch.object(harness, "JOURNAL", journal):
            fixed = harness.normalize_caveman(mixed)
            self.assertIn(block, fixed)
            self.assertEqual(tomllib.loads(mixed), tomllib.loads(fixed))
            self.assertEqual(harness.normalize_caveman(fixed), fixed)
            with self.assertRaises(ValueError):
                harness.normalize_caveman(mixed.replace("caveman-mcp", "custom-mcp"))
