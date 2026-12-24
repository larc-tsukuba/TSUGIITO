// Run with Node 22+: node --test tests/disease.test.mjs
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {indexDiseases, suggest, matchingCards, queryCards, indexSearch} from "../docs/disease.js";
const load = file => JSON.parse(readFileSync(new URL("../docs/data/" + file, import.meta.url)));
const data = indexDiseases(load("disease.json"));
const cards = load("manifest.json").sets.flatMap(s=>load(s.index)).filter(c=>c.impc_recheck !== "undecided");
const ids = entry => matchingCards(entry,cards).map(r=>r.card.card_id);
test("Exact English synonym and punctuation variants select the same disease, not its relatives", () => {
    const entry = data.entries.get("ORPHA:35710");
    for(const query of ["  CGgm ", "glucose – galactose   malabsorption", "glucosegalactose malabsorption",entry.name]){
        const [hit] = suggest(data.entries, query);
        assert.equal(hit.rank,0);
        assert.deepEqual(ids(hit.entry),ids(entry));
    }
    const matches = suggest(data.entries,"BMD");
    assert.ok(new Set(matches.filter(x=>!x.rank).map(x=>x.entry.id)).size>1);
    assert.deepEqual(matches.map(x=>x.rank),matches.map(x=>x.rank).sort());
    assert.equal(suggest(data.entries,"  -- ").length,0);
});
test("All associations are searchable, and a partner does not inherit an association", () => {
    const entry = data.entries.get("ORPHA:35710");
    const rows = matchingCards(entry,cards);
    assert.equal(rows.find(x=>x.card.card_id==="M013778").side,"MGI only");
    assert.ok(!entry.matches.has("Aqp1"));
    assert.ok(data.byMouse.get("Lss").slice(2).every(x=>matchingCards(x,cards).some(r=>r.card.known_gene==="Lss" || r.card.unknown_gene==="Lss")));
    assert.equal(data.byMouse.get("Cyp7a1")[0].matches.get("Cyp7a1")[0].id,"HGNC:2651");
    assert.equal(data.genes.Atad3a.length,3);
    assert.equal(data.genes["1700008P02Rik"].length,0);
    assert.ok(data.genes.Aqp1.length && !data.byMouse.has("Aqp1"));
    for (const n of [0,1,2]) assert.ok(cards.some(c=>
        Number(data.byMouse.has(c.unknown_gene))+Number(data.byMouse.has(c.known_gene))===n));
});
test("A two-sided match is counted once even in duplicate input", () => {
    const both = data.entries.get("ORPHA:84");
    const c = cards.find(c=>c.card_id==="A000584");
    assert.deepEqual(matchingCards(both,[c,c]),[{card:c,side:"Both"}]);
});
test("Synthetic conflicting presentation priorities and multiple sources", () => {
    const link = {id:"H1",priority:2};
    const synthetic = indexDiseases({genes:{M:[{id:"H1",symbol:"H"}]},diseases:{
        A:{name:"Alpha",aliases:[],links:[link]},
        B:{name:"Beta",aliases:[],links:[link,{...link,priority:1}]}
    }});
    assert.deepEqual(synthetic.byMouse.get("M").map(x=>x.id),["B","A"]);
    assert.equal(synthetic.entries.get("B").matches.get("M").length,2);
});

test("Three search fields match one card across sides or return a distinct union in order", () => {
    const visible = cards.filter(c => c.known_rule !== "any");
    const disease = data.entries.get("ORPHA:35710");
    const query = {gene:"aqp1", terms:new Set(["MP:0005291"]), disease};
    const hit = queryCards(visible, query);
    assert.deepEqual(hit.map(({card, side}) => [card.card_id, side]), [["M013778", "MGI only"]]);
    const expected = visible.filter(c => c.mp_term_id === "MP:0005291" ||
        [c.unknown_gene,c.known_gene].some(g => g === "Aqp1" || disease.matches.has(g)));
    const union = queryCards([...visible, hit[0].card], {...query, op:"OR"});
    assert.deepEqual(union.map(r => r.card.card_id), expected.map(c => c.card_id));
    assert.equal(union.length, 291);
    assert.equal(queryCards(visible, {...query, terms:new Set()}).length, 0);
    assert.equal(queryCards(visible, {...query, gene:"Slc5a1"}).length, 1);
});
test("An empty field is ignored and a card from a different partner cannot satisfy AND", () => {
    const a = {unknown_gene:"G", known_gene:"A", card_id:"a", mp_term_id:"MP:1"};
    const b = {...a, known_gene:"B", card_id:"b"};
    const disease = {matches:new Map([["B", []]])};
    const matches = (query) => queryCards([b,a],query).map(r=>r.card.card_id);
    assert.deepEqual(matches({gene:"A",disease}), []);
    assert.deepEqual(matches({gene:"A",disease,op:"OR"}), ["b","a"]);
    assert.deepEqual(matches({gene:"G",disease}), ["b"]);
    assert.deepEqual(matches({gene:"G", terms:new Set(["MP:2","MP:1"])}), ["b","a"]);
    assert.deepEqual(matches({disease,op:"OR"}), ["b"]);
});

test("Multiple genes and phenotypes are alternatives within each field, in original card order", () => {
    const visible = cards.filter(c => c.known_rule !== "any");
    const genes = new Map([["maf","Maf"],["cyp7a1","Cyp7a1"]]);
    const terms = new Set(["MP:0001304","MP:0005291"]);
    const disease = data.entries.get("ORPHA:35710");
    const geneHit = c => ["Maf","Cyp7a1"].some(g => c.unknown_gene === g || c.known_gene === g);
    const ids = list => list.map(c => c.card_id);
    const run = q => ids(queryCards(visible, q).map(r => r.card));
    assert.deepEqual(run({genes}), ids(visible.filter(geneHit)));
    assert.deepEqual(run({genes, terms}), ids(visible.filter(c => geneHit(c) && terms.has(c.mp_term_id))));
    assert.deepEqual(run({genes, terms, disease, op:"OR"}), ids(visible.filter(c =>
        geneHit(c) || terms.has(c.mp_term_id) || [c.unknown_gene,c.known_gene].some(g => disease.matches.has(g)))));
});

test("Required selections apply across OR groups and independent same-field joins", () => {
    const cards = [
        ["x","Maf","G","P"], ["y","G","Maf","Q"], ["z","A","B","P"], ["w","Maf","B","R"],
    ].map(([card_id,unknown_gene,known_gene,mp_term_id]) => ({card_id,unknown_gene,known_gene,mp_term_id}));
    const query = indexSearch([...cards,cards[0]]);
    const ids = (fields, op="OR") => query(fields,op).map(r=>r.card.card_id);
    const genes = {kind:"gene", choices:[{keys:["maf"],required:true},{keys:["G"]}]};
    const terms = {kind:"phenotype", choices:[{keys:["P"]}]};
    const diseases = {kind:"disease", choices:[{keys:["A","G"]},{keys:["B"]}], all:true};
    assert.deepEqual(ids([genes,terms]), ["x","y"]);
    assert.deepEqual(ids([genes,terms],"AND"), ["x"]);
    assert.deepEqual(ids([diseases]), ["z"]);
    assert.equal(query([diseases])[0].side,"Both");
    assert.deepEqual(ids([{...genes, choices:[genes.choices[0]]}]), ["x","y","w"]);
    assert.deepEqual(ids([{kind:"phenotype",all:true,choices:[{keys:["P","R"]},{keys:["R"]}]}]), ["w"]);
    assert.deepEqual(ids([{kind:"gene",all:true,choices:[{keys:["Maf"]},{keys:["B"]}]}]), ["w"]);
    assert.deepEqual(ids([{kind:"phenotype",all:true,choices:[{keys:["P"]},{keys:["Q"]}]}]), []);
});

test("Indexed matches agree with the direct card predicates for every join", () => {
    const visible = cards.filter(c=>c.known_rule !== "any");
    const search = indexSearch(visible);
    const genes = ["Maf", "Cyp7a1"];
    const terms = ["MP:0001304", "MP:0005291"];
    const sources = ["ORPHA:35710", "ORPHA:84"].map(id=>data.entries.get(id).matches);
    for (const op of ["AND","OR"]) for (const all of [false,true]) {
        const fields = [
            {kind:"gene", choices:genes.map((g,i)=>({keys:[g],required:i===0}))},
            {kind:"phenotype", choices:terms.map(t=>({keys:[t]})), all},
            {kind:"disease", choices:sources.map(s=>({keys:s.keys()}))},
        ];
        const expected = visible.filter(c=>{
            const pair=[c.unknown_gene,c.known_gene];
            const remaining = [pair.includes(genes[1]),terms[all?"every":"some"](t=>c.mp_term_id===t),
                sources.some(s=>pair.some(g=>s.has(g)))];
            return pair.includes(genes[0]) && remaining[op==="AND"?"every":"some"](Boolean);
        });
        assert.deepEqual(search(fields,op).map(row=>row.card.card_id), expected.map(c=>c.card_id));
    }
});
