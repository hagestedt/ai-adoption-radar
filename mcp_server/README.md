# AI Adoption Radar — MCP server

A minimal [Model Context Protocol](https://modelcontextprotocol.io) server that
exposes the AI Adoption Radar SDK to MCP clients (Claude Desktop, Claude Code).
It is a **thin consumer** of `adoption_radar.RadarService` — the same SDK the
REST API uses — over stdio transport.

## Tools

| Tool | Arguments | Returns |
| --- | --- | --- |
| `list_tracked_tools` | — | The curated basket of tracked AI/agent repos. |
| `get_adoption_trend` | `repo`, `days=30`, `metric="stars"` | A metric time series for one tool. |
| `top_movers` | `metric="stars"`, `window=7`, `limit=5`, `by="absolute"` | Biggest movers over a window. |
| `compare_tools` | `repo_a`, `repo_b`, `days=30`, `metric="stars"` | Side-by-side trend of two tools. |

Valid metrics: `stars`, `forks`, `open_issues`, `watchers`.
`repo` accepts a slug (`owner/name`), a bare name, or a display name.

## Install & run

```bash
# from the repo root, with the venv active
uv pip install -e ".[mcp]"
python -m mcp_server.server          # speaks MCP over stdio
```

By default it reads the committed seed database (`data/sample.db`). Point it at
another DB with the `ADOPTION_RADAR_DB` environment variable.

## Register with Claude Code

```bash
claude mcp add adoption-radar -- python -m mcp_server.server
```

## Register with Claude Desktop

Add to `claude_desktop_config.json` (macOS:
`~/Library/Application Support/Claude/claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "adoption-radar": {
      "command": "python",
      "args": ["-m", "mcp_server.server"],
      "env": {
        "ADOPTION_RADAR_DB": "/absolute/path/to/ai-adoption-radar/data/sample.db"
      }
    }
  }
}
```

> Tip: use the Python interpreter from this project's virtualenv (e.g.
> `/absolute/path/to/ai-adoption-radar/.venv/bin/python`) as the `command` so the
> `mcp` and `adoption_radar` packages are importable.

## Example prompts

- "List the AI tools the adoption radar tracks."
- "Show me Ollama's star trend over the last 30 days."
- "What were the top 5 movers by stars this week?"
- "Compare vLLM and llama.cpp on stars over the last month."
