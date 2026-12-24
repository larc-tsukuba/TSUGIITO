// Asks the server questions over each transport and compares the answers with the table that a reader downloads.
// MCP_URL=http://localhost:8788/mcp node --test   tests a running server, such as the Worker, instead of the one in memory
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { after, before, test } from "node:test";
import { Client, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";
import { StdioClientTransport } from "@modelcontextprotocol/client/stdio";
import { createMcpHandler } from "@modelcontextprotocol/server";
import { load } from "../src/node.js";
import { createServer } from "../src/server.js";

const FILES = new URL("../../docs/files/", import.meta.url);
let client, table;

/** Rows of a CSV file as objects. */
function parse(text) {
    const rows = [[""]];
    let quoted = false;
    for (let i = 0; i < text.length; i++) {
        const c = text[i], row = rows.at(-1);
        if (quoted && c === '"' && text[i + 1] === '"') { row[row.length - 1] += '"'; i++; }
        else if (c === '"') quoted = !quoted;
        else if (!quoted && c === ",") row.push("");
        else if (!quoted && c === "\n") rows.push([""]);
        else row[row.length - 1] += c;
    }
    const [head, ...body] = rows.filter((row) => row.length > 1);
    return body.map((row) => Object.fromEntries(head.map((name, i) => [name, row[i]])));
}

async function connect(transport) {
    const made = new Client({ name: "test", version: "1.0.0" }, { versionNegotiation: { mode: "auto" } });
    await made.connect(transport);
    return made;
}

async function ask(name, args, by = client) {
    const result = await by.callTool({ name, arguments: args });
    assert.ok(!result.isError, result.content[0].text);
    assert.deepEqual(JSON.parse(result.content[0].text), result.structuredContent);
    return result.structuredContent;
}

/** Every page of a list of cards. */
async function askAll(name, args) {
    const cards = [];
    for (let offset = 0; offset !== undefined;) {
        const page = await ask(name, { ...args, limit: 100, offset });
        cards.push(...page.cards);
        offset = page.next_offset;
        if (offset === undefined) assert.equal(page.total, cards.length);
    }
    return cards;
}

const ids = (rows) => rows.map((row) => row.card_id);

before(async () => {
    const { chat } = JSON.parse(await readFile(new URL("files.json", FILES), "utf-8"));
    table = parse(await readFile(new URL(chat.name, FILES), "utf-8"));
    const url = process.env.MCP_URL;
    const handler = url ? null : createMcpHandler(() => createServer(load));
    client = await connect(new StreamableHTTPClientTransport(new URL(url ?? "http://test.local/mcp"),
        url ? {} : { fetch: (to, init) => handler.fetch(new Request(to, init)) }));
});
after(() => client.close());

test("every tool is marked read-only", async () => {
    const { tools } = await client.listTools();
    assert.deepEqual(tools.map((tool) => tool.name).sort(), ["fetch", "get_card", "get_gene_cards", "get_gene_findings", "get_phenotype_cards", "search"]);
    for (const tool of tools) assert.ok(tool.annotations.readOnlyHint && tool.description && tool.inputSchema.type === "object", tool.name);
});

test("the cards of a gene are those of the table", async () => {
    for (const gene of ["Maf", "Mylip", "Pten", "Trp53", "Ctsk", "Cdc42"]) {
        for (const [role, column] of [["unknown", "unknown_gene"], ["known", "linked_known_gene"]]) {
            const cards = await askAll("get_gene_cards", { gene: gene.toUpperCase(), role });
            assert.deepEqual(ids(cards).sort(), ids(table.filter((row) => row[column] === gene)).sort(), `${gene} ${role}`);
        }
    }
});

test("the cards of a phenotype keep lists, ranks and scores", async () => {
    for (const phenotype of ["hyperactivity", "decreased bone mineral density", "abnormal spleen morphology"]) {
        const cards = await askAll("get_phenotype_cards", { phenotype });
        const wanted = table.filter((row) => row.phenotype === phenotype);
        const short = (row) => [row.card_id, Number(row.list_number), Number(row.rank_in_list), row.unknown_gene, row.linked_known_gene];
        assert.deepEqual(cards.map(short), wanted.map(short));
        cards.forEach((card, i) => assert.ok(Math.abs(card.evidence_score - wanted[i].evidence_score) < 0.0051, card.card_id));
    }
    const { total, cards } = await ask("get_phenotype_cards", { phenotype: "MP:0000063", link_type: "Ligand–receptor" });
    assert.equal(total, 5);
    assert.ok(cards.every((card) => card.link_types.includes("Ligand–receptor")));
});

test("a card carries its papers, crosses and mice", async () => {
    const rows = table.filter((_, i) => i % 1500 === 0).concat(table.find((row) => row.card_id === "A001581"));
    for (const row of rows) {
        const card = await ask("get_card", { card_id: row.card_id.toLowerCase() });
        assert.equal(card.known_gene_pmids ?? "", row.known_gene_pmids);
        assert.equal(card.linking_evidence.join(" | "), row.linking_evidence);
        assert.equal(card.impc_conditions, row.impc_conditions);
        assert.ok(card.mouse_strains[row.unknown_gene] && card.mouse_strains[row.linked_known_gene]);
        assert.ok(card.url.endsWith(`#card=${row.card_id}`));
    }
    const vldlr = await ask("get_card", { card_id: "A001581" });
    assert.ok(vldlr.crosses.length && vldlr.known_gene_descriptions.every((line) => line.pmid === "12167620"));
});

test("untested cards are left out and counted", async () => {
    const row = (await ask("get_phenotype_cards", { phenotype: "increased bone mineral density", include_untested: true, list_number: 7 })).cards[0];
    assert.ok(row.untested);
    const without = await ask("get_phenotype_cards", { phenotype: "increased bone mineral density", list_number: 7 });
    assert.equal(without.total, 0);
    assert.ok(without.untested_left_out > 0);
});

test("findings without a card are listed", async () => {
    const { findings } = await ask("get_gene_findings", { gene: "Mylip" });
    assert.ok(findings.some((finding) => finding.cards === 0) && findings.some((finding) => finding.cards > 0));
    const { findings: open } = await ask("get_gene_findings", { gene: "Cd79a", only_unreported: true });
    assert.ok(open.every((finding) => finding.status_in_mgi.startsWith("Not yet")));
});

test("what is not there is said, and nothing else is read", async () => {
    for (const [name, args] of [["get_gene_cards", { gene: "Foxq99" }], ["get_gene_cards", { gene: "../release" }], ["get_card", { card_id: "X000001" }],
        ["get_card", { card_id: "../../package" }], ["get_phenotype_cards", { phenotype: "purple tail" }], ["fetch", { id: "gene:../terms" }]]) {
        const result = await client.callTool({ name, arguments: args });
        assert.ok(result.isError, `${name} ${JSON.stringify(args)}`);
    }
    const { phenotypes } = await ask("get_phenotype_cards", { phenotype: "bone mineral density" });
    assert.ok(phenotypes.length > 1);
});

test("search and fetch have the form ChatGPT asks for", async () => {
    for (const [query, id] of [["Maf", "gene:Maf"], ["hyperactivity", "phenotype:MP:0001399"], ["A001581", "card:A001581"], ["Maf Mylip", "gene:Mylip"]]) {
        const { results } = await ask("search", { query });
        assert.ok(results.some((result) => result.id === id), query);
        const found = await ask("fetch", { id });
        assert.ok(found.id === id && found.title && found.url.startsWith("https://") && JSON.parse(found.text));
    }
    assert.deepEqual((await ask("search", { query: "zzzz" })).results, []);
});

test("no answer is longer than Claude takes", async () => {
    for (const [name, args] of [["get_phenotype_cards", { phenotype: "abnormal behavior", limit: 100 }], ["get_gene_cards", { gene: "Pten", role: "known", limit: 100 }],
        ["fetch", { id: "gene:Pten" }], ["get_gene_findings", { gene: "Trp53" }], ["get_card", { card_id: "M010466" }]]) {
        const size = JSON.stringify((await ask(name, args))).length;
        assert.ok(size < 150000, `${name}: ${size}`);
    }
});

test("the server answers over stdio", { skip: Boolean(process.env.MCP_URL) }, async () => {
    const local = await connect(new StdioClientTransport({ command: process.execPath, args: ["src/node.js"], cwd: new URL("..", import.meta.url) }));
    assert.equal((await ask("get_card", { card_id: "A001581" }, local)).linked_known_gene, "Vldlr");
    await local.close();
});
