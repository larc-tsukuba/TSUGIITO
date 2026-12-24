// TSUGIITO MCP server as a Cloudflare Worker. The data are the static assets of the Worker (wrangler.jsonc).
import { createMcpHandler } from "@modelcontextprotocol/server";
import { createServer } from "./server.js";

// files read more than once, kept while the Worker stays in memory
const kept = new Map();

export default {
    async fetch(request, env) {
        const { pathname } = new URL(request.url);
        if (pathname === "/") return Response.redirect("https://larc-tsukuba.github.io/TSUGIITO/", 302);
        if (pathname !== "/mcp") return new Response("Not found\n", { status: 404 });
        const load = async (name) => {
            if (kept.has(name)) return kept.get(name);
            const file = await env.ASSETS.fetch(`https://assets.local/${name}.json`);
            const content = file.ok ? await file.json() : null;
            if (name === "release" || name === "terms") kept.set(name, content);
            return content;
        };
        return createMcpHandler(() => createServer(load)).fetch(request);
    },
};
