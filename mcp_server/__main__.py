"""Run the MCP server over stdio: `python -m mcp_server` from the repository root."""
from mcp_server.server import create_server


def main() -> None:
    create_server().run()  # transport defaults to stdio


if __name__ == "__main__":
    main()
