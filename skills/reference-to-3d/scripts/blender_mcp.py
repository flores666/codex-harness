#!/usr/bin/env python3
"""Run one explicitly selected Blender Python job through a private stdio MCP session."""
import argparse
import asyncio
import os
from pathlib import Path
import shutil
import subprocess
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP


def serve(blender, script, args):
    server = FastMCP("Blender reference modeling", log_level="WARNING")

    @server.tool()
    async def run_blender() -> str:
        """Run the preselected background job in the caller's working directory."""
        command = [
            blender, "--background", "--factory-startup", "--disable-autoexec",
            "--python-exit-code", "1", "--python", script, "--", *args,
        ]
        # Keep Blender's output off the MCP transport and stream long render logs.
        result = await anyio.run_process(
            command, stdin=subprocess.DEVNULL, stdout=sys.stderr, stderr=sys.stderr, check=False
        )
        if result.returncode:
            raise RuntimeError(f"Blender exited with status {result.returncode}")
        return "Blender job completed."

    server.run(transport="stdio")


async def run(blender, script, args):
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve()), "--serve", blender, script, *args],
        cwd=Path.cwd(),
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        handshake = await session.initialize()
        print(f"MCP {handshake.protocolVersion} • {handshake.serverInfo.name}", flush=True)
        result = await session.call_tool("run_blender", {})
        for item in result.content:
            if item.type == "text":
                print(item.text, file=sys.stderr if result.isError else sys.stdout)
        return int(bool(result.isError))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", metavar="BLENDER", help=argparse.SUPPRESS)
    parser.add_argument("script", type=Path, help="Reviewed bpy script for this task")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="Arguments passed after Blender's --")
    options = parser.parse_args()
    script = options.script.resolve()
    if not script.is_file() or script.suffix != ".py":
        parser.error("Pass an existing Blender Python script (.py).")
    if options.serve:
        return serve(options.serve, str(script), options.args)
    binary = os.environ.get("BLENDER_BIN") or shutil.which("blender") or Path(sys.executable).with_name("blender")
    if not Path(binary).is_file() or not os.access(binary, os.X_OK):
        parser.error("Set BLENDER_BIN to the absolute path of an installed Blender executable.")
    return asyncio.run(run(str(Path(binary).resolve()), str(script), options.args))


if __name__ == "__main__":
    sys.exit(main())
