// The TSUGIITO MCP server: six read-only tools over the files that build_data.py writes.
// `load(name)` resolves to the parsed file data/<name>.json, or to null where there is none. It is the only thing that differs
// between Node (node.js) and a Cloudflare Worker (worker.js). The server keeps no state and writes no log of what is asked.
import { McpServer } from "@modelcontextprotocol/server";
import * as z from "zod/v4";

const SITE = "https://larc-tsukuba.github.io/TSUGIITO/";
const MOST = 100;
const NOTE = "Cards are proposals for experiments, not findings. Ranks restart in every list of every phenotype.";
const LINK_TYPES = ["Direct relation", "Transcriptional regulation", "Ligand–receptor", "Protein family", "Shared GO-MF", "Shared GO-CC",
    "Shared pathway", "Protein complex", "Physical interaction", "Experimental protein links", "Co-expression"];
const ROLES = { unknown: "unknown_gene", known: "linked_known_gene" };

const INSTRUCTIONS = `TSUGIITO pairs two mouse genes for one phenotype on a research card. IMPC found the phenotype in the knockout of the unknown gene, and MGI does not report it for that gene. MGI papers report it for the linked known gene, and a recorded molecular relation links the two genes.

How to use the tools
- Start from a gene with get_gene_cards, or from a phenotype with get_phenotype_cards. Read a card with get_card before you describe its evidence, papers, mice or crosses.
- get_gene_findings lists what IMPC found in a gene, also where there is no card.
- Genes are current mouse symbols; case does not matter. Synonyms and human-only symbols are not known.

How to report
- A card is a proposal for an experiment. Do not say that the relation causes the phenotype.
- Ranks restart in every list of every phenotype. Give rank_in_list with list_number and never compare ranks between lists. Read the lists in the order 1 to 8. Cards in list 8 reach the score threshold only with protein-family evidence, so a high score there does not make them stronger.
- "Not yet reported in MGI" means that MGI has no annotation; a paper may still report it.
- untested cards come from embryos, late adults and hemizygotes. The site hides them at first because too few published double mutants exist to check the rule that makes them. It does not mean that they cannot be tested (in Japanese: 未検証, not テスト不能). They are left out unless include_untested is true. When the answer says that some were left out, tell the user.
- Give the card_id and its url for each card you name, and only PMIDs that the tools return. Keep general knowledge apart from what the tools return, and name the TSUGIITO release.`;

const cardUrl = (id) => `${SITE}#card=${id}`;
const geneUrl = (symbol) => `${SITE}#gene=${symbol}`;
const same = (a, b) => a.toLowerCase() === b.trim().toLowerCase();

/** A result as structured data and, for clients that read text only, as the same data in JSON. */
const answer = (data) => ({ content: [{ type: "text", text: JSON.stringify(data) }], structuredContent: data });
const problem = (text) => ({ content: [{ type: "text", text }], isError: true });

export function createServer(load) {
    const server = new McpServer({ name: "tsugiito", title: "TSUGIITO", version: "1.0.0", websiteUrl: SITE }, { instructions: INSTRUCTIONS });
    const info = () => load("release");
    const findGene = async (symbol) => {
        const name = symbol.trim().toLowerCase();
        return /^[\w.-]+$/.test(name) ? load(`gene/g_${name}`) : null;
    };
    const noGene = (symbol) => problem(`TSUGIITO has no card and no IMPC finding for "${symbol}". Check that it is the current mouse gene symbol; do not fill in from memory.`);
    const findCard = async (id, { bucket }) => {
        const [, letter, number] = id.trim().toUpperCase().match(/^([A-Z])(\d{6})$/) ?? [];
        return letter ? (await load(`card/${letter}${Math.floor(Number(number) / bucket)}`))?.[letter + number] ?? null : null;
    };
    const findPhenotypes = async (query) => {
        const terms = await load("terms");
        const exact = terms.filter(([mp, name]) => same(mp, query) || same(name, query));
        const words = query.toLowerCase().split(/\s+/).filter(Boolean);
        return exact.length ? exact : terms.filter(([, name]) => words.every((word) => name.toLowerCase().includes(word)));
    };
    const phenotypeRow = ([mp_id, phenotype, cards, untested_cards]) => ({ phenotype, mp_id, cards, untested_cards });

    /** One page of card rows after the filters, with how many untested cards the question left out. */
    const listCards = (rows, release, { phenotype, link_type, linked_known_gene, unknown_gene, list_number, include_untested, limit, offset }) => {
        const matching = rows.map((row) => Object.fromEntries(release.row.map((field, i) => [field, row[i]]))).filter((card) =>
            (!phenotype || same(card.phenotype, phenotype) || same(card.mp_id, phenotype))
            && (!link_type || card.link_types.includes(link_type))
            && (!linked_known_gene || same(card.linked_known_gene, linked_known_gene))
            && (!unknown_gene || same(card.unknown_gene, unknown_gene))
            && (!list_number || card.list_number === list_number));
        const listed = matching.filter((card) => include_untested || !card.untested);
        const page = listed.slice(offset, offset + limit);
        return {
            total: listed.length,
            untested_left_out: matching.length - listed.length,
            ...(offset + page.length < listed.length && { next_offset: offset + page.length }),
            lists: Object.fromEntries([...new Set(page.map((card) => card.list_number))].sort().map((n) => [n, release.lists[n]])),
            cards: page.map(({ untested, ...card }) => ({ ...card, ...(untested && { untested: true }), url: cardUrl(card.card_id) })),
        };
    };

    const paging = {
        include_untested: z.boolean().default(false).describe("Also list the cards from embryos, late adults and hemizygotes, whose rule has not been checked against published double mutants"),
        limit: z.number().int().min(1).max(MOST).default(25),
        offset: z.number().int().min(0).default(0).describe("next_offset of the page before"),
    };
    const link_type = z.enum(LINK_TYPES).optional().describe("Only cards with this kind of linking evidence");
    const register = (name, title, description, inputSchema, run, outputSchema) => server.registerTool(name, {
        title, description, inputSchema: z.object(inputSchema), ...(outputSchema && { outputSchema: z.object(outputSchema) }),
        annotations: { title, readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
    }, run);

    register("get_gene_cards", "Cards of a gene",
        "List the research cards of a mouse gene. role 'unknown': what IMPC found in this gene's knockout that MGI does not report, and the known genes that may explain it. role 'known': findings in other genes that this gene may help to explain.",
        {
            gene: z.string().min(1).max(50).describe("Mouse gene symbol, for example Maf"),
            role: z.enum(["unknown", "known"]).default("unknown"),
            phenotype: z.string().max(200).optional().describe("Exact phenotype name or MP ID"),
            link_type, ...paging,
        },
        async ({ gene, role, ...filters }) => {
            const [release, entry] = await Promise.all([info(), findGene(gene)]);
            if (!entry) return noGene(gene);
            const listed = listCards(entry[role], release, filters);
            const other = role === "unknown" ? "known" : "unknown";
            return answer({
                release: release.release, note: NOTE, gene: entry.gene, mgi_id: entry.mgi_id, url: geneUrl(entry.gene), role: ROLES[role],
                cards_in_other_role: entry[other].filter((row) => filters.include_untested || !row[3]).length, ...listed,
            });
        });

    register("get_gene_findings", "IMPC findings of a gene",
        "List the phenotypes IMPC found in the knockout of a mouse gene, whether MGI reports each, how many cards it has, and how many of the gene's papers are in the research field of the phenotype (a low share marks a finding outside the gene's usual field).",
        {
            gene: z.string().min(1).max(50).describe("Mouse gene symbol, for example Maf"),
            only_unreported: z.boolean().default(false).describe("Leave out the findings that MGI reports"),
        },
        async ({ gene, only_unreported }) => {
            const [release, entry] = await Promise.all([info(), findGene(gene)]);
            if (!entry) return noGene(gene);
            const findings = entry.findings.filter((finding) => !only_unreported || finding.status_in_mgi.startsWith("Not yet"));
            return answer({ release: release.release, gene: entry.gene, mgi_id: entry.mgi_id, url: geneUrl(entry.gene), total: findings.length, findings });
        });

    register("get_phenotype_cards", "Cards of a phenotype",
        "List the research cards of one phenotype in the order of the site. Give the Mammalian Phenotype name or MP ID. A name that is not exact returns the phenotypes that contain its words.",
        {
            phenotype: z.string().min(1).max(200).describe("For example hyperactivity or MP:0001399"),
            linked_known_gene: z.string().max(50).optional().describe("Only cards with this linked known gene"),
            list_number: z.number().int().min(1).max(8).optional().describe("Only cards of this list"),
            link_type, ...paging,
        },
        async ({ phenotype, ...filters }) => {
            const [release, found] = await Promise.all([info(), findPhenotypes(phenotype)]);
            if (!found.length) return problem(`No phenotype with a card matches "${phenotype}". Try fewer words, or use search.`);
            if (found.length > 1) {
                return answer({ release: release.release, note: "Several phenotypes match. Call again with one of these names.",
                    total: found.length, phenotypes: found.slice(0, MOST).map(phenotypeRow) });
            }
            const rows = await load(`term/${found[0][0].slice(3)}`);
            return answer({ release: release.release, note: NOTE, ...phenotypeRow(found[0]), ...listCards(rows, release, filters) });
        });

    /** The whole card: its evidence and crosses, the mice of both genes, and what MGI curators wrote about the known gene. */
    const wholeCard = async (id) => {
        const release = await info();
        const card = await findCard(id, release);
        if (!card) return null;
        const [unknown, known] = await Promise.all([findGene(card.unknown_gene), findGene(card.linked_known_gene)]);
        const papers = new Set(String(card.known_gene_pmids ?? "").split("; "));
        const { crosses, ...facts } = card;
        return {
            release: release.release, note: NOTE, url: cardUrl(card.card_id), ...facts, list_name: release.lists[card.list_number],
            known_gene_descriptions: known.descriptions.filter(([term, pmid]) => papers.has(pmid) && card.known_gene_phenotypes_in_mgi.includes(term))
                .slice(0, 20).map(([phenotype, pmid, text]) => ({ phenotype, pmid, text })),
            crosses, mouse_strains: { source: `IMSR, read on ${release.imsr_read}`, [card.unknown_gene]: unknown.strains, [card.linked_known_gene]: known.strains },
        };
    };

    register("get_card", "One research card",
        "Read one card in full: the IMPC finding, what MGI papers report for the linked known gene with PMIDs, every linking evidence with its source, the mouse strains, and the crosses that would test the pair.",
        { card_id: z.string().max(20).describe("For example A001581") },
        async ({ card_id }) => {
            const card = await wholeCard(card_id);
            return card ? answer(card) : problem(`There is no card "${card_id}" on the site.`);
        });

    // the two tools that ChatGPT expects from a source it may search (https://developers.openai.com/api/docs/mcp)
    register("search", "Search TSUGIITO",
        "Find genes, phenotypes and cards by name. The query is a mouse gene symbol, words of a phenotype name, an MP ID or a card ID, or several gene symbols. Pass an id of the results to fetch.",
        { query: z.string().max(300) },
        async ({ query }) => {
            const release = await info();
            const words = [...new Set(query.split(/[\s,;]+/).filter(Boolean))].slice(0, 8);
            const [card, phenotypes, genes] = await Promise.all([findCard(query, release), findPhenotypes(query), Promise.all(words.map(findGene))]);
            const results = [
                ...(card ? [{ id: `card:${card.card_id}`, title: `Card ${card.card_id}: ${card.unknown_gene} × ${card.linked_known_gene}, ${card.phenotype}`, url: cardUrl(card.card_id) }] : []),
                ...genes.filter(Boolean).map((entry) => ({ id: `gene:${entry.gene}`, url: geneUrl(entry.gene),
                    title: `${entry.gene}: ${entry.unknown.length} cards as the unknown gene, ${entry.known.length} as the linked known gene` })),
                ...(query.trim() ? phenotypes : []).slice(0, 20).map(([mp, name, cards, untested]) => ({ id: `phenotype:${mp}`, title: `${name}: ${cards + untested} cards`,
                    url: `https://www.informatics.jax.org/vocab/mp_ontology/${mp}` })),
            ];
            return answer({ results });
        }, { results: z.array(z.object({ id: z.string(), title: z.string(), url: z.string() })) });

    register("fetch", "Read a search result", "Read a gene, phenotype or card that search returned, by its id.",
        { id: z.string().min(1).max(100) },
        async ({ id }) => {
            const [kind, name = ""] = id.split(/:(.*)/s);
            const release = await info();
            const all = { include_untested: false, limit: 50, offset: 0 };
            const reply = (title, url, data) => answer({ id, title, url, text: JSON.stringify(data), metadata: { release: release.release } });
            if (kind === "card") {
                const card = await wholeCard(name);
                if (card) return reply(`${card.unknown_gene} × ${card.linked_known_gene}, ${card.phenotype}`, card.url, card);
            } else if (kind === "gene") {
                const entry = await findGene(name);
                if (entry) {
                    return reply(`Cards of ${entry.gene}`, geneUrl(entry.gene), { note: NOTE, findings: entry.findings,
                        as_unknown_gene: listCards(entry.unknown, release, all), as_linked_known_gene: listCards(entry.known, release, all) });
                }
            } else if (kind === "phenotype") {
                const [term] = (await load("terms")).filter(([mp]) => same(mp, name));
                if (term) {
                    return reply(`Cards of ${term[1]}`, `https://www.informatics.jax.org/vocab/mp_ontology/${term[0]}`,
                        { note: NOTE, ...phenotypeRow(term), ...listCards(await load(`term/${term[0].slice(3)}`), release, all) });
                }
            }
            return problem(`There is nothing with the id "${id}". Use an id that search returned.`);
        }, { id: z.string(), title: z.string(), text: z.string(), url: z.string(), metadata: z.record(z.string(), z.unknown()).optional() });

    return server;
}
