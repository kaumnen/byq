#!/usr/bin/env python3
"""Use `uq mcp` through the official Python client, in all versions of the protocol that it knows: mcp_client.py BINARY"""
import asyncio, os, subprocess, sys, tempfile

MCP = "2.4.1"


def python_mcp():
    import fetch
    venv = os.path.join(fetch.CACHE, f"mcp-{MCP}")
    path = os.path.join(venv, "bin", "python")
    if not os.path.exists(os.path.join(venv, "done")):
        subprocess.run([sys.executable, "-m", "venv", "--clear", venv], check=True)
        subprocess.run([path, "-m", "pip", "install", "-q", "--disable-pip-version-check", f"mcp=={MCP}"], check=True)
        open(os.path.join(venv, "done"), "w").close()
    return path


async def talk(binary, mode, version):
    from mcp import Client, MCPError, StdioServerParameters
    from mcp.client.stdio import stdio_client
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "app.yaml")
        with open(path, "w") as f:
            f.write("# about\nimage:\n  tag: \"1.0\" # now\n")
        async with Client(stdio_client(StdioServerParameters(command=binary, args=["mcp", "--root", root])), mode=mode) as c:
            assert c.protocol_version == version, c.protocol_version
            assert mode == version or "ireduce" in c.instructions and c.server_info.name == "uq"
            assert [t.name for t in (await c.list_tools()).tools] == ["query", "edit", "convert", "outline"]

            async def call(tool, **arguments):
                r = await c.call_tool(tool, arguments)
                return r.is_error, "\n".join(b.text for b in r.content)

            assert await call("query", file="app.yaml", expression=".image.tag") == (False, "1.0\n")
            assert await call("convert", file="app.yaml", output_format="json") == (False, '{\n  "image": {\n    "tag": "1.0"\n  }\n}\n')
            assert await call("outline", file="app.yaml") == (False, "map, 1 key\n  image: map, 1 key\n    tag: string\n")
            failed, text = await call("edit", file="app.yaml", expression='.image.tag = "1.1"')
            assert not failed and '+  tag: "1.1" # now' in text, text
            with open(path) as f:
                assert f.read() == "# about\nimage:\n  tag: \"1.1\" # now\n"
            failed, text = await call("query", file="../x.yaml", expression=".")
            assert failed and "outside" in text, text
            try:
                await c.call_tool("rm", {})
                assert False, "there is no such tool"
            except MCPError as e:
                assert "Unknown tool" in str(e), e
    print(f"{mode}: ok, speaks {version}")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    binary = os.path.abspath(sys.argv[1])
    if sys.argv[2:] != ["run"]:
        # without -I it would take mcp.py from this folder
        sys.exit(subprocess.run([python_mcp(), "-I", os.path.abspath(__file__), binary, "run"]).returncode)
    for mode, version in ("legacy", "2025-11-25"), ("auto", "2026-07-28"), ("2026-07-28", "2026-07-28"):
        asyncio.run(asyncio.wait_for(talk(binary, mode, version), 60))


if __name__ == "__main__":
    main()
