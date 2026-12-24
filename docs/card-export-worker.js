import {readEntry, workbook} from "./export-workbook.js?v=1";

// The local release contains one CSV for all cards, including optional ones.
// Respect quoted commas, escaped quotes, and line breaks inside a field.
export function* csvRows(text) {
    const field = /(?:"((?:[^"]|"")*)"|([^",\r\n]*))(,|\r\n?|\n|$)/y;
    let row = [];
    while (field.lastIndex < text.length) {
        const match = field.exec(text);
        if (!match) throw Error("Invalid card data");
        row.push(match[2] ?? match[1].replaceAll('""', '"'));
        if (match[3] !== ",") {
            yield row;
            row = [];
        }
    }
}

const fields = [
    "organ_systems", "impc_conditions", "link_types", "known_gene_models",
    "linking_evidence", "supportive_evidence", "linking_pmids", "known_gene_phenotypes_in_mgi",
    "known_gene_pmids", "additional_allele_records", "other_mgi_reports_of_unknown_gene"
];

export function joinCards(text, cards, release) {
    const pending = new Map(cards.map(c => [c.id, c]));
    if (pending.size !== cards.length) throw Error("Duplicate card");
    const rows = csvRows(text);
    const header = rows.next().value;
    const index = Object.fromEntries(header.map((key, i) => [key, i]));
    if (!fields.every(key => key in index)) throw Error("Missing card columns");
    for (const values of rows) {
        const card = pending.get(values[index.card_id]);
        if (!card) continue;
        if (values.length !== header.length || values[index.release] !== release ||
            values[index.mp_id] !== card.mp || values[index.unknown_gene_mgi_id] !== card.impc.id ||
            values[index.linked_known_gene_mgi_id] !== card.mgi.id) throw Error("Different release");
        card.details = Object.fromEntries(fields.map(key => [key, values[index[key]]]));
        pending.delete(card.id);
        if (!pending.size) return;
    }
    throw Error("Missing cards");
}

const identifiers = [["Rank", 10], ["Card ID", 15], ["IMPC gene", 16], ["Phenotype", 42], ["MGI gene", 16]];
const keys = c => [c.rank, c.id, c.impc.gene, c.phenotype, c.mgi.gene];
const summary = [...identifiers, ["Link types", 28],
    ["IMPC papers across topics", 19], ["IMPC total papers", 17], ["IMPC research topics", 43],
    ["IMPC human disease associations", 46],
    ["MGI papers across topics", 19], ["MGI total papers", 17], ["MGI research topics", 43],
    ["MGI human disease associations", 46], ["MGI mouse models", 28], ["IMPC conditions", 33],
    ["Organ systems", 32], ["Untested", 14], ["MP ID", 17], ["IMPC gene MGI ID", 18],
    ["MGI gene MGI ID", 18], ["Release", 16], ["Card URL", 55]];
const evidence = [["Linking evidence", 60], ["Supporting evidence", 46], ["Linking PMIDs", 26],
    ["MGI phenotypes and reports", 60], ["MGI report PMIDs", 26], ["Additional allele records", 50],
    ["Other MGI reports for the IMPC gene", 50]];

function side(s) {
    return [s.across, s.total, s.topics.map(([name,n]) => name + " (" + n + " / " + s.total + ")").join("; "),
        s.diseases.map(([name,id,match,related]) => name + " [" + id + "]" +
            (match ? " · Matching: " + match : "") + (related ? " · Related: " + related : "")).join("; ")];
}
function overview(c, release, base) {
    const d = c.details;
    return [...keys(c), d.link_types, ...side(c.impc), ...side(c.mgi), c.model || d.known_gene_models,
        d.impc_conditions, d.organ_systems, c.untested ? "Yes" : "No", c.mp, c.impc.id, c.mgi.id,
        release, base + "#card=" + encodeURIComponent(c.id)];
}
function details(c) {
    return fields.slice(4).map(key => c.details[key]);
}

function tsvLine(values) {
    return values.map(value => {
        const text = String(value ?? "").replace(/[\r\n\t]+/g, " ");
        // Prevent spreadsheet applications from interpreting data as formulas.
        return /^\s*[=+@-]/.test(text) ? "'" + text : text;
    }).join("\t") + "\r\n";
}
function tsv({cards, release, base}) {
    const names = [...summary, ...evidence].map(([name]) => name.toLowerCase().replaceAll(" ", "_"));
    const parts = ["\ufeff", tsvLine(names)];
    for (const c of cards) parts.push(tsvLine([...overview(c, release, base), ...details(c)]));
    return new Blob(parts, {type:"text/tab-separated-values;charset=utf-8"});
}

function* topics(cards) {
    for (const c of cards) {
        const left = c.impc.topics, right = c.mgi.topics;
        for (const [i, [name]] of (left.length ? left : right).entries()) {
            yield [...keys(c), name, left[i]?.[1], c.impc.total, right[i]?.[1], c.mgi.total];
        }
    }
}
function* diseases(cards) {
    for (const c of cards) {
        for (const [role, side] of [["IMPC", c.impc], ["MGI", c.mgi]]) {
            for (const association of side.diseases) yield [...keys(c), role, side.gene, ...association];
        }
    }
}

// Keep long evidence intact even above Excel's 32,767-character cell limit.
// Only sheets with long values get additional columns, never additional cards.
function table(name, columns, rows, height) {
    const widths = columns.map(() => 1);
    for (const row of rows) row.forEach((v,i) => {
        if (typeof v === "string") widths[i] = Math.max(widths[i], Math.ceil(v.length / 32000));
    });
    if (widths.some(n => n > 1)) {
        columns = columns.flatMap(([title, width], i) => Array.from({length:widths[i]}, (_, j) =>
            [j ? title + " (continued " + (j+1) + ")" : title, width]));
        rows = rows.map(row => row.flatMap((v,i) => widths[i] === 1 ? v :
            Array.from({length:widths[i]}, (_, j) => v?.slice(j*32000, (j+1)*32000))));
    }
    return {name, columns, rows, height};
}
export function exportFile({format, cards, release, base, query}) {
    if (format === "tsv") return tsv({cards, release, base});
    return workbook([
        table("Cards", summary, cards.map(c => overview(c, release, base)), 58),
        table("Evidence", [...identifiers, ...evidence], cards.map(c => [...keys(c), ...details(c)]), 80),
        {name:"Topics", columns:[...identifiers, ["MeSH topic", 38], ["IMPC topic papers", 18],
            ["IMPC total papers", 18], ["MGI topic papers", 18], ["MGI total papers", 18]], rows:topics(cards)},
        {name:"Diseases", columns:[...identifiers, ["Side", 12], ["Mouse gene", 16], ["Human disease", 48],
            ["Disease ID", 22], ["Matching human phenotypes", 54], ["Related human phenotypes", 54],
            ["Disease URL", 54]], rows:diseases(cards), height:58},
        {name:"Guide", freeze:1, columns:[["TSUGIITO", 25], ["Release", 17], ["Description", 90]], height:54, rows:[
            ["Results", release, query],
            ["Cards", release, cards.length + " cards across all pages, in the order shown. Use Card ID to join sheets."],
            ["Rank", release, "Linked MGI genes for the same IMPC gene and phenotype share a rank."],
            ["Papers", release, "Total papers have MeSH terms. Papers across topics count each paper once. Individual topics can overlap."],
            ["Missing values", release, "An empty cell indicates unavailable or inapplicable data. Zero is a measured count."],
            ["Diseases", release, "Matching and related human phenotypes refer to the IMPC finding in the current search. A disease association alone does not establish a disease model."],
            ["Evidence", release, "Each card suggests a comparison. The absence of a matching MGI annotation does not rule out earlier reports in the literature."]
        ]}
    ]);
}

async function run(request) {
    const {release, cards} = request;
    const manifest = await fetch("./files/files.json", {cache:"no-cache"}).then(r => r.json());
    const folder = "tsugiito_" + release;
    if (manifest.release !== release || manifest.full.name !== folder + "_full.zip") throw Error("Release mismatch");
    const response = await fetch("./files/" + manifest.full.name);
    if (!response.ok) throw Error("Missing archive");
    const buffer = await response.arrayBuffer();
    if (buffer.byteLength !== manifest.full.bytes) throw Error("Incomplete archive");
    joinCards(await readEntry(buffer, folder + "/cards.csv"), cards, release);
    return exportFile(request);
}
if (typeof WorkerGlobalScope !== "undefined") {
    self.onmessage = async ({data}) => {
        try {
            self.postMessage({file: await run(data)});
        } catch (error) {
            self.postMessage({error: error.message});
        }
    };
}
