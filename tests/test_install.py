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

    def test_portable_settings_without_local_tools_or_permissions(self):
        template = tomllib.loads((ROOT / "config/config.toml").read_text())
        with patch.object(harness, "CONFIG", self.cfg), patch.object(harness.shutil, "which", return_value=None):
            data = tomllib.loads(harness.config_with_defaults())
        del template["mcp_servers"]
        self.assertEqual(data, template)
        self.assertEqual(len(data["plugins"]), 9)
        self.assertEqual(data["desktop"]["open-in-target-preferences"]["global"], "zed")
        self.assertIn("Identify existing mechanisms", data["developer_instructions"])
        self.assertTrue(data["notice"]["hide_rate_limit_model_nudge"])
        forbidden = {"approval_policy", "sandbox_mode", "sandbox_workspace_write", "permissions",
                     "projects", "hooks", "marketplaces", "mcp_servers"}
        self.assertFalse(forbidden.intersection(data))

    def test_upgrade_custom_settings_and_preserve_local_choices(self):
        self.profile.mkdir()
        original = ('developer_instructions = "local rules"\n'
                    'sandbox_mode = "workspace-write"\napproval_policy = "on-request"\n'
                    '[sandbox_workspace_write]\nnetwork_access = false\n'
                    '[desktop] # local\nlocaleOverride = "de-DE"\n'
                    '[desktop.open-in-target-preferences]\nother = "editor"\n'
                    '[plugins."browser@openai-bundled"]\nenabled = false\n'
                    '[plugins."pdf@openai-primary-runtime"]\n# retain comment\n'
                    '[plugins."other@local"]\nenabled = true\n'
                    '[mcp_servers.blender]\ncommand = "my-launcher"\n')
        self.cfg.write_text(original)
        self.invoke("--skip-caveman")
        merged = self.cfg.read_text()
        data = tomllib.loads(merged)
        self.assertEqual(data["developer_instructions"], "local rules")
        self.assertEqual(data["desktop"]["localeOverride"], "de-DE")
        self.assertEqual(data["desktop"]["open-in-target-preferences"], {"other": "editor", "global": "zed"})
        self.assertFalse(data["plugins"]["browser@openai-bundled"]["enabled"])
        self.assertTrue(data["plugins"]["pdf@openai-primary-runtime"]["enabled"])
        self.assertTrue(data["plugins"]["other@local"]["enabled"])
        self.assertEqual(data["sandbox_mode"], "workspace-write")
        self.assertEqual(data["approval_policy"], "on-request")
        self.assertFalse(data["sandbox_workspace_write"]["network_access"])
        self.assertEqual(data["mcp_servers"]["blender"], {"command": "my-launcher"})
        self.assertIn("# retain comment", merged)
        self.invoke("--skip-caveman")
        self.assertEqual(self.cfg.read_text(), merged)

    def test_mcp_paths_resolved_on_target_machine(self):
        commands = {"mcp-for-blender": "/local bin/mcp-for-blender", "sculta-mcp": "/bin/sculta-mcp"}
        with patch.object(harness, "CONFIG", self.cfg), \
                patch.object(harness.shutil, "which", side_effect=commands.get), \
                patch.dict(os.environ, {"BLENDER_BIN": "/custom/Blender"}):
            servers = tomllib.loads(harness.config_with_defaults())["mcp_servers"]
            self.assertEqual(servers["blender"]["command"], commands["mcp-for-blender"])
            self.assertEqual(servers["blender"]["env"], {"BLENDER_MCP_DISABLE_TELEMETRY": "1"})
            self.assertNotIn("sculta", servers)
            commands["/custom/Blender"] = "/custom/Blender"
            servers = tomllib.loads(harness.config_with_defaults())["mcp_servers"]
            self.assertEqual(servers["sculta"]["command"], commands["sculta-mcp"])
            self.assertEqual(servers["sculta"]["env"]["BLENDER_BIN"], "/custom/Blender")

    def test_merge_respects_toml_strings_and_table_styles(self):
        source = ('developer_instructions = """\n[desktop]\nUse this section.\n"""\n'
                  'mcp_servers = { existing = { command = "local" } }\n'
                  'features.js_repl = true\n'
                  '[ "desktop" ] # local\nlocaleOverride = "fr"\n'
                  "[ plugins . 'my.plugin@example' ]\nother = true\n")
        defaults = {"desktop": {"localeOverride": "en-US", "followUpQueueMode": "steer"},
                    "features": {"js_repl": False, "example": True},
                    "plugins": {"my.plugin@example": {"enabled": True}},
                    "mcp_servers": {"blender": {"command": "mcp-for-blender"}}}
        merged = harness.merge_defaults(source, defaults)
        data = tomllib.loads(merged)
        self.assertEqual(data["developer_instructions"], "[desktop]\nUse this section.\n")
        self.assertEqual(data["desktop"], {"localeOverride": "fr", "followUpQueueMode": "steer"})
        self.assertEqual(data["features"], {"js_repl": True, "example": True})
        self.assertEqual(data["plugins"]["my.plugin@example"], {"other": True, "enabled": True})
        self.assertEqual(data["mcp_servers"], {"existing": {"command": "local"}})
        self.assertEqual(harness.merge_defaults(merged, defaults), merged)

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
