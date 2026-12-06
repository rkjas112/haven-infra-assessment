"""
B3 (assignment task B2): the MCP server exposes the cost-tag check as one tool, check_plan.

The tests talk to the server through the SDK's own Client over an in-process connection,
so they exercise real MCP tool listing, argument validation and structured results without
a subprocess or network.
"""
import asyncio
import json
import os
from pathlib import Path

from mcp import Client

import scripts.cost_tag_check as ctc
from mcp_server.server import create_server

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = REPO_ROOT / "fixtures" / "plan.json"


def call_check_plan(server, plan_path):
    async def go():
        async with Client(server) as client:
            tools = [tool.name for tool in (await client.list_tools()).tools]
            return tools, await client.call_tool("check_plan", {"plan_path": plan_path})

    return asyncio.run(go())


def test_check_plan_tool_returns_addresses_missing_the_tag():
    tools, result = call_check_plan(create_server(root=REPO_ROOT), "fixtures/plan.json")

    assert tools == ["check_plan"]  # exactly one tool
    assert result.is_error is False
    assert result.structured_content == {
        "plan_path": "fixtures/plan.json",
        "passed": False,
        "missing_tag": [
            "aws_lambda_function.mls_feed_sync",
            "aws_s3_bucket.listing_media",
            "aws_s3_bucket.scratch",
        ],
        "idempotency_key": ctc.idempotency_key(json.loads(FIXTURE.read_text())),
    }


def test_check_plan_tool_refuses_paths_outside_its_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (root / "plan.json").write_text(FIXTURE.read_text())
    secret = tmp_path / "secret.json"
    secret.write_text('{"resource_changes": [], "token": "s3cr3t-value"}')
    os.symlink(secret, root / "link.json")  # a link inside the root pointing outside it
    server = create_server(root=root)

    # Inside the root works.
    _, ok = call_check_plan(server, "plan.json")
    assert ok.is_error is False and ok.structured_content["passed"] is False

    # Traversal, an absolute path, and an escaping symlink are refused without reading the file.
    for escape in ("../secret.json", str(secret), "link.json"):
        _, refused = call_check_plan(server, escape)
        assert refused.is_error is True, escape
        text = refused.content[0].text
        assert "outside the allowed root" in text, (escape, text)
        assert "s3cr3t-value" not in text
