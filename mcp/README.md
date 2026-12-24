# TSUGIITO MCP server

Lets Claude and other chats that speak the [Model Context Protocol](https://modelcontextprotocol.io/) look up the TSUGIITO cards themselves. It has read-only tools, keeps no state, and writes no log of the questions.

| Tool | Answers |
|---|---|
| `get_gene_cards` | Cards in which a gene is the unknown gene, or the linked known gene |
| `get_gene_findings` | What IMPC found in a gene, and whether MGI reports it |
| `get_phenotype_cards` | Cards of a phenotype, by list and rank |
| `get_card` | One card: papers, linking evidence, mouse strains and crosses |
| `search`, `fetch` | The two tools ChatGPT expects of a source |

The [rules for reading the cards](src/server.js) go to the chat with the tools. Every answer names the release and links each card to the site. Untested cards (embryos, late adults, hemizygotes) are left out and counted unless the chat asks for them.

The answers hold data of other databases, which stay under [the terms of each source](https://larc-tsukuba.github.io/TSUGIITO/notes.html#licences).

## Use it on your computer

You need Node.js 22 or later and Python 3.12.

```bash
cd mcp
npm ci
npm run data    # writes mcp/data from docs/data: 13,271 files, 124 MB, not kept in Git
npm test
claude mcp add tsugiito -- node /path/to/TSUGIITO/mcp/src/node.js
```

The last line is for Claude Code. For Claude Desktop, add the server to `claude_desktop_config.json`:

```json
{"mcpServers": {"tsugiito": {"command": "node", "args": ["/path/to/TSUGIITO/mcp/src/node.js"]}}}
```

## Put it on the web

[worker.js](src/worker.js) runs the same server as a Cloudflare Worker, with the data as its static files. This makes `https://tsugiito-mcp.ACCOUNT.workers.dev/mcp` public:

```bash
npx wrangler login
npm run data && npm run deploy
```

A reader adds that address in Claude under Settings > Connectors, as a custom connector without sign-in. Run the second line again after each release: the Worker holds a copy of the data.

`npm run worker` starts the Worker on this computer; `MCP_URL=http://127.0.0.1:8788/mcp npm test` then puts the tests to it.
