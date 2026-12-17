"""Install the files in this checkout into a local Codex profile."""
import argparse
from contextlib import contextmanager, nullcontext
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile

if sys.version_info < (3, 11):
    sys.exit("Python 3.11 or newer is required.")
import tomllib

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
CODEX = Path(os.environ.get("CODEX_HOME") or HOME / ".codex").resolve()
CAVE = HOME / ".caveman"
CONFIG = CODEX / "config.toml"
HOOKS = CODEX / "hooks.json"
JOURNAL = CAVE / "integrations/codex.json"
MARKER = CAVE / "mcp/codex.json"
PENDING = JOURNAL.with_name(".pending-codex.json")
DEFAULT_GATEWAY = "http://127.0.0.1:8787"
CAVEMAN_VERSION = "1.3.1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return path.read_text(encoding="utf-8") if path.exists() else ""


def atomic_write(path, data, *, restore_from=None):
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(data)
        if restore_from:
            shutil.copystat(restore_from, tmp.name)
        elif path.exists():
            shutil.copymode(path, tmp.name)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def toml_key(key):
    return key if re.fullmatch(r"[a-zA-Z0-9_-]+", key) else json.dumps(key, ensure_ascii=False)


def table_layout(text):
    """Map table paths to header ends. Inline tables are closed to later additions."""
    headers, inline = {}, set()
    parent, start = (), 0
    for match in re.finditer(r"(?m)^[ \t]*(?:\[.*|([^#=\n]+?)=[ \t]*\{.*)$", text):
        try:
            # A header inside a multiline value leaves the preceding TOML incomplete.
            tomllib.loads(text[start:match.start()])
            table = tomllib.loads(f"[{match[1]}]" if match[1] else match[0])
        except tomllib.TOMLDecodeError:
            continue
        path = ()
        while isinstance(table, dict) and table:
            key, table = next(iter(table.items()))
            path += (key,)
        if match[1]:
            inline.add(parent + path)
        else:
            parent = path
            headers[path] = match.end()
        start = match.end()
    return headers, inline


def merge_defaults(text, defaults):
    """Fill missing leaves without rewriting local tables, comments or Caveman markers."""
    current = tomllib.loads(text)
    headers, inline = table_layout(text)
    insertions = {}
    tables = {}

    def merge(local, values, path=(), pos=0, prefix=""):
        for key, value in values.items():
            name = toml_key(key)
            if isinstance(value, dict):
                parts = (*path, key)
                if parts in inline:
                    continue
                if key not in local:
                    local[key] = {}
                    merge(local[key], value, parts, None)
                    continue
                require(isinstance(local[key], dict), f"Conflicting local [{'.'.join(parts)}] setting")
                if parts in headers:
                    merge(local[key], value, parts, headers[parts])
                else:
                    # The local file may declare this table implicitly through dotted keys.
                    merge(local[key], value, parts, pos, prefix + name + ".")
            elif key not in local:
                local[key] = value
                lines = tables.setdefault(path, []) if pos is None else insertions.setdefault(pos, [])
                lines.append(f"{prefix}{name} = {json.dumps(value, ensure_ascii=False)}")

    merge(current, defaults)
    for pos, lines in sorted(insertions.items(), reverse=True):
        extra = "\n".join(lines)
        if pos:
            text = text[:pos] + "\n" + extra + text[pos:]
        else:
            text = extra + "\n" + text
    for path, lines in tables.items():
        if text and not text.endswith("\n"):
            text += "\n"
        text += f"\n[{'.'.join(map(toml_key, path))}]\n" + "\n".join(lines) + "\n"
    require(tomllib.loads(text) == current, "Cannot safely merge the local TOML layout")
    return text


def normalize_caveman(text):
    """Move intact native tables together if Codex inserted other tables between them."""
    if not JOURNAL.is_file():
        return text
    operations = json.loads(read(JOURNAL))["operations"]
    owned = next((o["owned"] for o in operations if o["kind"] == "codex-config"), None)
    require(owned and owned["root_block"] in text, "Changed Caveman provider. Inspect caveman doctor codex.")
    block = owned["tables_block"]
    if block in text:
        return text
    first, *body, last = block.splitlines()
    require(text.count(first) == text.count(last) == 1, "Missing or duplicate Caveman markers")
    before, middle = text.split(first)
    middle, after = middle.split(last)
    # Only move exact, journaled sections. Never drop user settings or comments.
    for table in "\n".join(body).split("\n\n"):
        require(middle.count(table) == 1, "Caveman settings changed. Inspect caveman doctor codex.")
        middle = middle.replace(table, "", 1)
    result = before + middle.strip("\n") + "\n\n" + block + after
    require(tomllib.loads(result) == tomllib.loads(text), "Unsafe Caveman block relocation")
    return result


def skill_links():
    yield CODEX / "AGENTS.md", ROOT / "AGENTS.md"
    for folder in sorted((ROOT / "skills").iterdir()):
        if folder.is_dir() and not folder.name.startswith("."):
            require((folder / "SKILL.md").is_file(), f"Missing SKILL.md in {folder}")
            yield CODEX / "skills" / folder.name, folder


def linked(path, source):
    return path.is_symlink() and path.resolve() == source.resolve()


def configure_environment():
    require(CODEX == (HOME / ".codex").resolve(),
            "Native Caveman requires ~/.codex. Use --skip-caveman for another CODEX_HOME.")
    require(Path(os.environ.get("CAVEMAN_HOME", CAVE)).resolve() == CAVE.resolve(),
            "Native install expects ~/.caveman. Use --skip-caveman for another CAVEMAN_HOME.")
    require(shutil.which("codex"), "Install Codex CLI and run codex login first.")
    local = json.loads(read(HOME / ".caveman-cloud/config.json") or "{}")
    gateway = os.environ.setdefault("CAVE_GATEWAY_URL", local.get("gatewayUrl") or DEFAULT_GATEWAY)
    require(re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", gateway)
            and int(gateway.rsplit(":", 1)[1]) <= 65535,
            "Set CAVE_GATEWAY_URL to a local proxy on 127.0.0.1 or use --skip-caveman.")
    mode = local.get("think", {}).get("mode") or local.get("wrap", {}).get("mode") or "compress"
    require(os.environ.setdefault("CAVEMAN_WRAP_MODE", mode) == "compress",
            "Set CAVEMAN_WRAP_MODE=compress or use --skip-caveman.")
    os.environ.update(CAVEMAN_OFFLINE="1", CAVEMAN_PLAIN="1", CAVEMAN_TELEMETRY="0")


def check_provider(settings):
    # Caveman selects /chatgpt from ~/.codex/auth.json. Never copy credentials.
    auth = json.loads(read(CODEX / "auth.json") or "{}")
    require(isinstance(auth.get("tokens"), dict) and auth["tokens"],
            "Use codex login with ChatGPT (file storage), or install with --skip-caveman.")
    require(not (auth.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")),
            "OPENAI_API_KEY selects API billing. Unset it for ChatGPT or use --skip-caveman.")
    require(not os.path.lexists(PENDING), "Unfinished Caveman transaction. Inspect caveman doctor codex.")
    if not JOURNAL.exists():
        require("model_provider" not in settings and
                "caveman" not in settings.get("model_providers", {}) and
                "caveman" not in settings.get("mcp_servers", {}) and not MARKER.exists(),
                "Existing provider or unmanaged Caveman setup. Inspect it or use --skip-caveman.")
    else:
        check_route(settings)


def check_route(settings):
    provider = settings.get("model_providers", {}).get("caveman", {})
    require(settings.get("model_provider") == "caveman" and provider.get("requires_openai_auth")
            and provider.get("base_url") == os.environ["CAVE_GATEWAY_URL"] + "/chatgpt",
            "Expected the local Caveman ChatGPT route. Check CAVE_GATEWAY_URL and config.toml.")
    mcp = settings.get("mcp_servers", {}).get("caveman", {})
    require(mcp.get("command") and mcp.get("enabled", True)
            and "caveman_retrieve" not in mcp.get("disabled_tools", [])
            and "caveman_retrieve" in mcp.get("enabled_tools", ["caveman_retrieve"]),
            "Enable the Caveman MCP server and caveman_retrieve in config.toml.")


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def caveman_binaries(install):
    if install and not shutil.which("caveman"):
        require(shutil.which("npm"), "Install Node.js >= 22.13 and npm first.")
        run("npm", "install", "--global", "--prefix", HOME / ".local", "--no-audit",
            "--no-fund", "--ignore-scripts", "--engine-strict", f"@caveman-ai/cli@{CAVEMAN_VERSION}")
        print("Add $HOME/.local/bin to your PATH if it is missing.")
    version = json.loads(run("caveman", "--version", stdout=subprocess.PIPE).stdout)["version"]
    require(tuple(map(int, version.split("."))) >= tuple(map(int, CAVEMAN_VERSION.split("."))),
            f"Update Caveman to {CAVEMAN_VERSION} or newer.")
    status = subprocess.run(["caveman", "setup", "--json"], stdout=subprocess.PIPE)
    if install and status.returncode == 1 and not json.loads(status.stdout)["ready"]:
        run("caveman", "setup", "--install")
        status = run("caveman", "setup", "--json", stdout=subprocess.PIPE)
    status.check_returncode()
    return {entry["name"]: entry["path"] for entry in json.loads(status.stdout)["binaries"]}


def proxy_running(proxy):
    port = os.environ["CAVE_GATEWAY_URL"].rsplit(":", 1)[1]
    with socket.socket() as sock:
        sock.settimeout(2)
        if sock.connect_ex(("127.0.0.1", int(port))) != 0:
            return False
    data = run(proxy, "status", "--json", "--port", port, stdout=subprocess.PIPE)
    state = json.loads(data.stdout)
    require(state.get("owner") in ("start", "wrap") and state.get("port") == int(port)
            and state.get("mode") == "compress" and state.get("recovery_via_mcp") is True,
            f"Port {port} needs a local Caveman proxy with compression and MCP recovery.")
    return True


def enable_caveman():
    before = tomllib.loads(read(CONFIG))
    run("caveman", "enable", "codex")
    installed = tomllib.loads(read(CONFIG))
    check_route(installed)
    del installed["model_provider"]
    for section in ("model_providers", "mcp_servers"):
        del installed[section]["caveman"]
        if not installed[section] and section not in before:
            del installed[section]
    require(installed == before, "Caveman changed unrelated settings")


def retrieve(mcp, handle):
    messages = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05",
         "capabilities": {}, "clientInfo": {"name": "codex-harness", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/call", "params": {
            "name": "caveman_retrieve", "arguments": {"recovery_handle": handle}}},
    ]
    payload = "".join(json.dumps({"jsonrpc": "2.0", **msg}) + "\n" for msg in messages)
    result = run(mcp, input=payload.encode(), stdout=subprocess.PIPE, timeout=15)
    replies = {item.get("id"): item for item in map(json.loads, result.stdout.splitlines())}
    require("result" in replies[1] and "result" in replies[2]
            and not replies[2]["result"].get("isError"), "Caveman MCP retrieval failed")
    return replies[2]["result"]["content"][0]["text"].encode()


def verify_caveman(binaries, start_proxy):
    settings = tomllib.loads(read(CONFIG))
    check_route(settings)
    mcp = settings["mcp_servers"]["caveman"]
    require(os.path.samefile(mcp["command"], binaries["caveman-mcp"])
            and not any(mcp.get(k) for k in ("args", "env", "cwd")),
            "Expected the native Caveman MCP command. Inspect config.toml.")
    info = json.loads(run("caveman", "doctor", "codex", stdout=subprocess.PIPE).stdout)
    required = ("routing", "lifecycle_hooks", "mcp_recovery", "tool_rewrite", "shared_runtime")
    require(info["state"] == "installed" and not info["transaction_pending"]
            and all(info["components"][k] for k in required),
            "Incomplete integration. Inspect caveman doctor codex.")
    proxy = binaries["caveman-proxy"]
    if not proxy_running(proxy):
        require(start_proxy, "Caveman proxy is down. Rerun ./install.sh.")
        # The native launcher starts a proxy with MCP recovery without a model call.
        run("caveman", "codex", "--version")
        require(proxy_running(proxy), "Caveman proxy did not start.")
    groups = json.loads(read(HOOKS))["hooks"]["PreToolUse"]
    hooks = [shlex.split(h["command"]) for group in groups for h in group["hooks"]
             if h.get("type") == "command" and h["command"].endswith(" shrink-hook")]
    require(len(hooks) == 1 and hooks[0][1:] == ["shrink-hook"]
            and os.path.samefile(hooks[0][0], shutil.which("caveman")),
            "Expected the native Caveman shrink-hook in hooks.json.")
    with tempfile.TemporaryDirectory() as work:
        source = b"".join(f"INFO fixture case_{i:04d} passed time=1.00ms\n".encode() for i in range(500))
        source += b"ERROR fixture sentinel failed due to invalid format\n"
        (Path(work) / "events.log").write_bytes(source)
        cmd = "grep fixture events.log"
        event = {"hook_event_name": "PreToolUse", "tool_name": "exec_command", "tool_input": {"command": cmd}}
        hook = run(*hooks[0], input=json.dumps(event).encode(), stdout=subprocess.PIPE)
        require(hook.stdout, "Caveman did not rewrite the test command. Check its compression mode.")
        updated = json.loads(hook.stdout)["hookSpecificOutput"]["updatedInput"]["command"]
        command = shlex.split(updated)
        require(command[1:] == ["shrink", "--", *cmd.split()]
                and os.path.samefile(command[0], hooks[0][0]), "Unexpected hook output")
        result = run(*command, cwd=work, capture_output=True)
        report = json.loads(result.stderr.splitlines()[-1])
        handle = report.get("recovery_handle")
        require(handle and report["tokens_after"] < report["tokens_before"] and
                b"sentinel failed" in result.stdout, "Compression failed. Check Caveman and ccr.db.")
        restored = retrieve(mcp["command"], handle)
        require(restored == source, "Caveman did not restore the original bytes")
        print(f"Caveman OK: {report['tokens_before']} -> {report['tokens_after']} estimated tokens, "
              f"{len(source)} bytes recovered via MCP. Review hook trust in Codex /hooks.")


def verify(binaries=None, *, start_proxy=False):
    for path, target in skill_links():
        require(linked(path, target) and path.exists(), f"Incorrect link: {path}")
    require(CONFIG.is_file() and config_with_defaults() == read(CONFIG),
            "Missing settings. Rerun ./install.sh.")
    print("Codex configuration and links OK.")
    if binaries is not None:
        verify_caveman(binaries, start_proxy)


def config_with_defaults():
    defaults = tomllib.loads((ROOT / "config/config.toml").read_text(encoding="utf-8"))
    current = read(CONFIG)
    existing = tomllib.loads(current).get("mcp_servers", {})
    # Treat a locally configured server as a unit, including its command and environment.
    for name, server in defaults.pop("mcp_servers", {}).items():
        if name in existing:
            continue
        command = shutil.which(server["command"])
        if not command or not os.path.isabs(command):
            continue
        server["command"] = command
        if name == "sculta":
            blender = shutil.which(os.getenv("BLENDER_BIN") or server["env"]["BLENDER_BIN"])
            if not blender or not os.path.isabs(blender):
                continue
            server["env"]["BLENDER_BIN"] = blender
        defaults.setdefault("mcp_servers", {})[name] = server
    return merge_defaults(current, defaults)


@contextmanager
def backup(files, links):
    """Save local files before changes and restore them if installation fails."""
    base = CODEX / "backups"
    base.mkdir(exist_ok=True, mode=0o700)
    folder = Path(tempfile.mkdtemp(prefix="codex-harness-", dir=base))
    print(f"Backup: {folder}", flush=True)
    snapshots = {path: folder / path.name if path.parent == CODEX
                 else folder / "caveman" / path.relative_to(CAVE) for path in files}
    for path, saved in snapshots.items():
        if path.exists():
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, saved)
    changed = []
    written = {}
    try:
        for path, target in links:
            saved = folder / path.relative_to(CODEX)
            if os.path.lexists(path):
                saved.parent.mkdir(parents=True, exist_ok=True)
                path.rename(saved)
            changed.append((path, saved, target))
            path.symlink_to(os.path.relpath(target, path.parent))
        # Record our writes before verification so rollback preserves later edits.
        yield written
    except BaseException:
        for path, saved, target in reversed(changed):
            if linked(path, target):
                path.unlink()
            elif os.path.lexists(path):
                print(f"Preserving concurrent change to {path}", file=sys.stderr)
                continue
            if os.path.lexists(saved):
                saved.rename(path)
        for path, saved in snapshots.items():
            if path.is_symlink() or (path in written and read(path) != written[path]):
                print(f"Preserving concurrent change to {path}", file=sys.stderr)
                continue
            if saved.exists():
                if (not path.exists() or path.read_bytes() != saved.read_bytes()
                        or path.stat().st_mode != saved.stat().st_mode):
                    atomic_write(path, saved.read_bytes(), restore_from=saved)
            else:
                path.unlink(missing_ok=True)
        raise


def install(caveman, dry):
    require(not (CODEX / "skills").is_symlink(), "Refusing to edit a symlinked skills directory")
    require(not (CODEX / "backups").is_symlink(), "Refusing to use a symlinked backups directory")
    links = [(path, target) for path, target in skill_links() if not linked(path, target)]
    previous = read(CONFIG)
    text = config_with_defaults()
    fresh = caveman and not JOURNAL.exists()
    if caveman:
        for folder in (CAVE / "integrations", CAVE / "mcp"):
            require(not folder.is_symlink(), f"Refusing a symlinked Caveman directory: {folder}")
        check_provider(tomllib.loads(text))
        text = normalize_caveman(text)
    write = text != previous
    files = [CONFIG] if write or fresh else []
    if fresh:
        files.extend([HOOKS, JOURNAL])
    for path in files:
        require(not path.is_symlink(), f"Refusing to overwrite a symlink: {path}")
    for path, target in links:
        print(f"Link {path} -> {target}")
    if write:
        print(f"Merge {CONFIG}")
    if dry:
        if caveman:
            print("Check or install Caveman, activate local Codex integration and test recovery.")
        return
    binaries = caveman_binaries(install=True) if caveman else None
    require(read(CONFIG) == previous, "Local config changed during setup. Rerun the installer.")
    (CODEX / "skills").mkdir(exist_ok=True)
    with (backup(files, links) if links or files else nullcontext()) as written:
        if write:
            atomic_write(CONFIG, text.encode())
        if fresh:
            enable_caveman()
        for path in files:
            written[path] = read(path)
        verify(binaries, start_proxy=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "verify"])
    parser.add_argument("--skip-caveman", action="store_true", help="Only manage Codex defaults and links")
    parser.add_argument("--dry-run", action="store_true", help="Preview installation without writing")
    args = parser.parse_args()
    if args.action == "verify" and args.dry_run:
        parser.error("--dry-run applies to install only")
    os.umask(0o077)
    os.environ["PATH"] += os.pathsep + str(HOME / ".local/bin")
    caveman = not args.skip_caveman
    if caveman:
        configure_environment()
    if args.action == "verify":
        verify(caveman_binaries(install=False) if caveman else None)
    elif args.dry_run:
        install(caveman, True)
    else:
        CODEX.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (CODEX / ".codex-harness.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            install(caveman, False)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"codex-harness: {exc}")
