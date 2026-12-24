import test from "node:test";
import assert from "node:assert/strict";
import {cardPage} from "../docs/card-pages.js";
import {snapshot} from "../docs/card-export.js";
import {csvRows, joinCards, exportFile} from "../docs/card-export-worker.js";
import {readEntry} from "../docs/export-workbook.js";

const card = n => ({
    card_id:"A" + n, mp_term_name:"Test & finding", mp_term_id:"MP:1",
    unknown_gene:"Sept1", unknown_mgi:"MGI:1", known_gene:"B" + n, known_mgi:"MGI:" + (n+2)
});
const data = {genes:{"MGI:1":[50, {"MP:1":[0.3, [0, 4], 4]}]}, terms:{"MP:1":[0, 1]}, topics:["Liver","Heart"]};
const collect = groups => snapshot(groups, data, (_,mp) => mp ?
    [["Disease", "D:1", "Example [HP:1]", "", "https://example.org"]] : [], () => "", () => false);

test("an export includes every page in the visible order, including groups spanning a page break", () => {
    const groups = [{cards:Array.from({length:999}, (_,i) => card(1000-i))}, {cards:[card(1)]}];
    const cards = collect(groups);
    assert.equal(cards.length, 1000);
    const page = cardPage(groups, 100, 10);
    assert.deepEqual(cards.slice(990).map(c => [c.rank,c.id]),
        page.rows.flatMap(r => r.cards.map(c => [r.rank,c.card_id])));
    assert.deepEqual(cards[0].impc.topics, [["Liver",0],["Heart",4]]);
    assert.equal(cards[0].mgi.total, null);
});

test("CSV parsing preserves multiline fields, commas and escaped quotes", () => {
    assert.deepEqual([...csvRows('id,text,n\r\n1,"a,b""c\nd",\r\n2,,3')],
        [["id","text","n"],["1",'a,b"c\nd',""],["2","","3"]]);
});

const header = "release,card_id,mp_id,unknown_gene_mgi_id,linked_known_gene_mgi_id," +
    "organ_systems,impc_conditions,link_types,known_gene_models,linking_evidence,supportive_evidence," +
    "linking_pmids,known_gene_phenotypes_in_mgi,known_gene_pmids,additional_allele_records,other_mgi_reports_of_unknown_gene\n";
const csv = header + 'r,A1,MP:1,MGI:1,MGI:3,Organ,Adult,Link,Model,"a\tb\nc",=formula,1234,Report,456,,\n';
const sample = () => collect([{cards:[card(1)]}]);
test("incomplete or mismatched releases cannot produce an export", () => {
    for (const text of [header, csv.replace("MGI:3","MGI:4"), csv.replace("MP:1","MP:2"), csv.replace("r,A1","x,A1")]) {
        assert.throws(() => joinCards(text, sample(), "r"));
    }
    assert.throws(() => joinCards(csv, [...sample(), ...sample()], "r"));
});
function request(format) {
    const cards = sample();
    joinCards(csv, cards, "r");
    return {cards, format, base:"https://example.org/results.html", query:"https://example.org/results.html#gene=Sept1", release:"r"};
}
test("TSV keeps one line per card, zero counts, missing values and stable fields", async () => {
    const blob = exportFile(request("tsv"));
    const lines = (await blob.text()).split("\r\n");
    assert.equal(lines.pop(), "");
    assert.equal(lines.length, 2);
    const names = lines[0].split("\t"), values = lines[1].split("\t");
    assert.equal(values.length, names.length);
    const value = name => values[names.indexOf(name)];
    assert.equal(value("card_id"), "A1");
    assert.equal(value("impc_research_topics"), "Liver (0 / 50); Heart (4 / 50)");
    assert.equal(value("mgi_total_papers"), "");
    assert.equal(value("linking_evidence"), "a b c");
    assert.equal(value("supporting_evidence"), "'=formula");
    assert.match(value("impc_human_disease_associations"), /HP:1/);
    assert.ok(!names.includes("evidence_score"));
});
test("XLSX keeps IDs as text, counts as numbers and long evidence in continuation columns", async () => {
    const req = request("xlsx");
    req.cards[0].details.linking_evidence = "a".repeat(40000) + "last";
    const file = await (await exportFile(req)).arrayBuffer();
    const sheet = i => readEntry(file, "xl/worksheets/sheet" + i + ".xml");
    const cards = await sheet(1);
    assert.match(cards, /<c r="C2" t="inlineStr">.*Sept1/);
    assert.match(cards, /Test &amp; finding/);
    assert.match(cards, /<c r="G2"><v>4<\/v>/);
    const evidence = await sheet(2);
    assert.ok(evidence.includes("continued 2") && evidence.includes("last"));
    assert.ok(evidence.includes("=formula") && !evidence.includes("<f>"));
    assert.match(await sheet(3), /<v>0<\/v>/);
    assert.match(await sheet(4), /HP:1/);
    assert.match(await sheet(5), /#gene=Sept1/);
});
