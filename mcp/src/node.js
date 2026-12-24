// TSUGIITO MCP server on this computer.
//   node src/node.js               over stdio, for Claude Desktop and Claude Code
//   node src/node.js --http 8787   over HTTP at http://localhost:8787/mcp, for tests; reachable from this computer only
import { readFile } from "node:fs/promises";
import { createServer as listen } from "node:http";
import { createMcpHandler } from "@modelcontextprotocol/server";
import { serveStdio } from "@modelcontextprotocol/server/stdio";
import { createServer } from "./server.js";

const DATA = new URL("../data/", import.meta.url);

export async function load(name) {
    try {
        return JSON.parse(await readFile(new URL(`${name}.json`, DATA), "utf-8"));
    } catch (error) {
        if (error.code === "ENOENT") return null;
        throw error;
    }
}

function serveHttp(port) {
    const handler = createMcpHandler(() => createServer(load));
    listen(async (request, response) => {
        const local = new Set([`localhost:${port}`, `127.0.0.1:${port}`]);
        const { host = "", origin } = request.headers;
        // a web page must not reach the server through a name that points to this computer
        if (!local.has(host) || (origin && !local.has(origin.replace(/^https?:\/\//, "")))) return response.writeHead(403).end();
        if (new URL(request.url, `http://${host}`).pathname !== "/mcp") return response.writeHead(404).end();
        const body = [];
        for await (const part of request) body.push(part);
        const reply = await handler.fetch(new Request(`http://${host}${request.url}`, {
            method: request.method, headers: request.headers, ...(body.length && { body: Buffer.concat(body) }),
        }));
        response.writeHead(reply.status, Object.fromEntries(reply.headers));
        for await (const part of reply.body ?? []) response.write(part);
        response.end();
    }).listen(port, "127.0.0.1", () => console.error(`TSUGIITO MCP server: http://localhost:${port}/mcp`));
}

if (process.argv[1] && import.meta.url === new URL(`file:///${process.argv[1].replaceAll("\\", "/").replace(/^\//, "")}`).href) {
    if (!await load("release")) {
        console.error("There are no data yet. Run: python build_data.py");
        process.exit(1);
    }
    const http = process.argv.indexOf("--http");
    if (http > 0) serveHttp(Number(process.argv[http + 1]) || 8787);
    else serveStdio(() => createServer(load));
}
