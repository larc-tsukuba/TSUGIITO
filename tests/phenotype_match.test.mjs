import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {diseasePage, matchLevel, matchOrder, prioritize, phenotypeGroups} from "../docs/phenotype-match.js";

test("Prioritize the IMPC side within the active disease selection, preserving ties", () => {
    const index = {matches:{mp:{a:[["h"], []], b:[[], ["h2"]]}}};
    const group = (unknown_gene) => ({mpId:"mp", cards:[{unknown_gene, known_gene:"A"}]});
    const groups = ["None", "B", "A", "B2", "Other"].map(group);
    const items = name => ({A:[{id:"a"}], B:[{id:"b"}], B2:[{id:"b"}]})[name];
    const order = accepts => prioritize(groups, index, items, accepts).rows.map(g => g.cards[0].unknown_gene);
    assert.deepEqual(order(() => true), ["A", "B", "B2", "None", "Other"]);
    assert.deepEqual(order(id => id === "b"), ["B", "B2", "None", "A", "Other"]);
    assert.equal(prioritize(groups, index, items, id => id === "b").count, 2);
    assert.equal(groups[0].cards[0].unknown_gene, "None");
    assert.equal(matchLevel(null, "mp", "a"), 0);
});

test("Each badge resolves to a sourced term and only Orphadata supplies clinical flags", () => {
    const load = name => JSON.parse(readFileSync(new URL("../docs/data/" + name + ".json", import.meta.url)));
    const index = load("phenotype_matches"), details = load("human_phenotypes");
    assert.equal(index.version, details.version);
    assert.equal(index.version, load("manifest").version);
    assert.equal(index.data.schema, 2);
    const {terms, labels} = details.data;
    for (const [id, rows] of Object.entries(terms)) {
        assert.equal(index.data.counts[id], Object.keys(rows).length);
        for (const [hp, flags] of Object.entries(rows)) {
            assert.ok(labels[hp] && (flags & 7));
            if (flags & 8) assert.ok(flags & 2);
        }
    }
    for (const [mp, diseases] of Object.entries(index.data.matches)) {
        assert.ok(index.data.mapped.includes(mp));
        for (const [id, [direct, related]] of Object.entries(diseases)) {
            assert.ok(direct.length + related.length > 0);
            for (const hp of direct) assert.ok(!related.includes(hp));
            for (const hp of [...direct, ...related]) {
                assert.ok(terms[id][hp]);
                assert.equal(index.data.flags[id][hp], terms[id][hp]);
                assert.equal(index.data.names[hp], labels[hp]);
            }
            for (const hp of related) {
                const [kind, mapped] = index.data.paths[mp][hp];
                assert.ok(["mapped", "broader", "narrower"].includes(kind));
                if (kind !== "mapped") {
                    assert.ok(labels[mapped]);
                    assert.equal(index.data.names[mapped], labels[mapped]);
                }
            }
        }
    }
});


test("Use curated direct matches for disease queries, respect explicit order and old links", () => {
    const disease = {diseaseQuery:true};
    assert.equal(matchOrder(null, {}), "off");
    assert.equal(matchOrder(null, disease), "direct");
    assert.equal(matchOrder("invalid", disease), "direct");
    assert.equal(matchOrder("first", disease), "first");
    assert.equal(matchOrder("off", disease), "off");
    assert.equal(matchOrder("direct", {}), "direct");
    const index = {matches: {mp: {wide: [[], ["w"]], ai: [["a"], []], human: [["h"], []]}},
        flags: {wide: {w: 10}, ai: {a: 4}, human: {h: 5}}};
    const groups = ["partner", "wide", "ai", "human", "human"].map(unknown_gene => ({
        mpId: "mp", cards: [{unknown_gene, known_gene: "human"}]
    }));
    const run = (mode, accepts = () => true) => prioritize(groups, index, name => [{id:name}], accepts, mode);
    const names = result => result.rows.map(g => g.cards[0].unknown_gene);
    assert.equal(run("direct").direct, 1);
    assert.equal(run("direct").count, 3);
    assert.deepEqual(names(run("direct")), ["human", "human", "partner", "wide", "ai"]);
    assert.deepEqual(names(run("first")), ["ai", "human", "human", "wide", "partner"]);
    assert.equal(run("off").rows, groups);
    assert.equal(run("direct", id => id !== "human").direct, 0);
    assert.deepEqual(names(run("first", id => id === "wide")), ["wide", "partner", "ai", "human", "human"]);
});

test("Disease names open a native HPO list, a Monarch list or the original record", () => {
    const item = {id:"ORPHA:1272", url:"original"};
    assert.equal(diseasePage({diseasePages:{[item.id]:item.id}}, item),
        "https://hpo.jax.org/browse/disease/ORPHA:1272");
    assert.equal(diseasePage(null, item), item.url);
    assert.equal(diseasePage(null, {id:"MONDO:0005148"}),
        "https://monarchinitiative.org/MONDO:0005148#disease-to-phenotype");
});

test("Paired tiles keep the same cards but differ in their default order", () => {
    const phenotype = {phenotypeOnly:true, diseaseFilter:true};
    const disease = {diseaseQuery:true};
    const groups = ["zero", "one", "match", "missing"].map(unknown_gene =>
        ({mpId:"mp", cards:[{unknown_gene}]}));
    const index = {matches:{mp:{d:[["h"], []]}}, flags:{d:{h:1}}};
    const results = (entry, choice) => prioritize(groups, index,
        gene => gene === "match" ? [{id:"d"}] : [], () => true, matchOrder(choice, entry));
    assert.deepEqual(results(phenotype).rows, groups);
    assert.deepEqual(results(disease).rows, [groups[2], groups[0], groups[1], groups[3]]);
    assert.equal(results(phenotype).direct, 1);
    assert.deepEqual(results(phenotype, "direct").rows, results(disease).rows);
    assert.deepEqual(results(disease, "off").rows, groups);
    assert.equal(matchOrder(null, {phenotypeOnly:true}), "off");
    assert.equal(matchOrder(null, {diseaseFilter:true}), "direct");
    assert.equal(matchOrder(null, {diseaseQuery:true, diseaseFilter:true}), "direct");
});

function exampleCard(impc, mgi, score, mp = "p") {
    return {
        unknown_gene: impc, unknown_mgi: impc, known_gene: mgi, known_mgi: mgi,
        mp_term_id: mp, mp_term_name: mp, card_id: [impc, mgi, mp].join("|"),
        evidence_score: score, rank_within_term: 10 - score
    };
}
const topics = {genes: {
    A: [30, {p: [0.51], q: [0]}], B: [1, {p: [0.51]}], C: [1, {p: [null]}],
    D: [10, {p: [0.5101]}], X: [2, {p: [0.80, [], 0]}], Y: [55, {p: [0.65, [], 55]}],
    Z: [60, {p: [0, [], 60]}]
}};
const cards = [
    exampleCard("A","Y",8), exampleCard("A","X",1), exampleCard("A","Z",9),
    exampleCard("A","Missing",10), exampleCard("A","X",2,"q"), exampleCard("B","Y",9),
    exampleCard("C","X",5), exampleCard("D","X",3)
];
const keys = rows => rows.map(row => row.key);

test("Lower IMPC similarity, then higher remaining MGI similarity, with missing values after zero", () => {
    const groups = phenotypeGroups(cards, topics);
    assert.deepEqual(keys(groups), ["A|q","A|p","B|p","D|p","C|p"]);
    assert.deepEqual(groups[1].cards.map(c => c.known_gene), ["X","Y","Z","Missing"]);
    const left = cards.filter(c => c.unknown_gene !== "A" || c.evidence_score >= 9);
    assert.deepEqual(keys(phenotypeGroups(left, topics)), ["B|p","A|p","D|p","C|p"]);
    assert.equal(groups.flatMap(g => g.cards).length, cards.length);
});

test("Hierarchy, symbols and IDs resolve ties independently of scores and release order", () => {
    const order = new Map([["q", 0], ["p", 1]]);
    const rows = [exampleCard("A","Z",9),exampleCard("A","X",1),exampleCard("B","X",10,"q")];
    const same = {genes:{A:[1,{p:[0]}], B:[1,{q:[0]}]}};
    for (const data of [same, undefined]) {
        const result = phenotypeGroups(rows, data, order);
        assert.deepEqual(keys(result), ["B|q","A|p"]);
        assert.deepEqual(result[1].cards.map(c => c.known_gene), ["X","Z"]);
        const flipped = rows.map(c => ({...c,evidence_score:-c.evidence_score,rank_within_term:0})).reverse();
        assert.deepEqual(phenotypeGroups(flipped, data, order).flatMap(g=>g.cards.map(c=>c.card_id)),
            result.flatMap(g=>g.cards.map(c=>c.card_id)));
    }
});

test("Direct disease matches keep the same two-sided MeSH order in each tier", () => {
    const groups = phenotypeGroups(cards, topics);
    const index = {matches: {p: {x: [["h"], []]}}, flags: {x: {h: 1}}};
    const items = gene => ["B","D"].includes(gene) ? [{id: "x"}] : [];
    assert.deepEqual(keys(prioritize(groups, index, items, () => true, "direct").rows),
        ["B|p","D|p","A|q","A|p","C|p"]);
});
