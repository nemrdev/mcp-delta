"""Allow running `python -m mcp_delta ...`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
