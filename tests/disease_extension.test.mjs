// node --test tests/disease_extension.test.mjs
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {clinicalLinks, extendDiseases, extendClasses, indexDiseases, indexClasses, matchingCards,
        suggest, groupMatches, diseaseCounts} from "../docs/disease.js";

const read = file => JSON.parse(readFileSync(new URL("../docs/data/" + file, import.meta.url)));
const base = read("disease.json");
const ext = read("disease_extension.json");
const data = indexDiseases(extendDiseases(base,ext));
const tree = indexClasses(extendClasses(read("disease_classes.json"),ext), data);
const all = read("manifest.json").sets.flatMap(s => read(s.index)).filter(c => c.impc_recheck !== "undecided");
const cards = all.filter(c => c.known_rule !== "any");

test("The extension preserves exact legacy IDs and keeps distinct types of evidence", () => {
    assert.throws(() => extendDiseases(base,{...ext,baseVersion:"different"}));
    assert.equal(data.entries.size,4361);
    for (const key of Object.keys(base.diseases)) assert.ok(data.entries.has(key));
    const entry = data.entries.get("MONDO:0005148");
    assert.equal(entry.matches.has("Adgra1"),false);
    assert.ok(entry.matches.get("Gipr").some(x=>x.source==="GWAS" && x.rs==="rs1800437"));
    assert.ok([...data.entries.values()].some(e=>e.links.some(l=>l.source==="ClinGen") && e.id.startsWith("ORPHA:")));
    for (const item of data.entries.values()) {
        for (const link of item.links) {
            if (link.source==="ClinGen") assert.ok(["Strong","Moderate","Definitive"].includes(link.assessment));
            if (link.source==="GWAS") assert.ok(link.p>0 && link.p<5e-8 && link.rs && link.study && link.pmids.length);
        }
    }
});
test("Common disease queries resolve to direct rather than descendant matches", () => {
    for (const [name,id,n] of [["T1D","0005147",41],["type 1 diabetes","0005147",41],
        ["T2DM","0005148",367],["type 2 diabetes mellitus","0005148",367],["hypertension","0005044",66]]) {
        const candidate = suggest(data.entries,name)[0];
        assert.equal(candidate.entry.id,"MONDO:"+id);
        assert.equal(candidate.rank,0);
        assert.equal(matchingCards(candidate.entry,cards).length,n);
    }
});
test("Mondo pathways and the diabetes shortcut deduplicate shared diseases and cards", () => {
    assert.equal(tree.paths.size,tree.groups.size);
    const group = tree.groups.get("group:TSUGIITO:diabetes");
    assert.equal(suggest(tree.groups,"diabetes mellitus")[0].entry,group);
    assert.equal(group.ids.size,36);
    const ids = new Set();
    for (const key of group.children) {
        for (const row of matchingCards(groupMatches(tree.groups.get(key),data.entries), cards)) ids.add(row.card.card_id);
    }
    assert.equal(ids.size,991);
    assert.equal(diseaseCounts(cards,data)(group),ids.size);
    assert.equal(matchingCards(groupMatches(group,data.entries), cards).length,ids.size);
    for (const node of tree.groups.values()) {
        for (const child of node.children) {
            for (const id of tree.groups.get(child).ids) assert.ok(node.ids.has(id));
        }
    }
});


test("Direct evidence URLs agree for quick and full searches, scoped to this gene and disease", () => {
    const quick = read("quick-disease.json").data;
    for (const [mouse, codes] of Object.entries(quick.brief)) {
        for (const code of codes) {
            const [id] = quick.labels[Math.floor(code / 3)];
            const rows = data.entries.get(id).matches.get(mouse);
            const links = clinicalLinks(rows);
            assert.deepEqual(quick.sources[mouse]?.[code] ?? [], links);
            const approved = new Set(rows.filter(r => r.source).map(r => r.url));
            assert.deepEqual(links.map(r => r[1]).sort(), [...approved].sort());
            for (const [label, url] of links) {
                assert.ok(label.startsWith("ClinGen") ?
                    ["CGGV", "CGGCIEX"].some(id => url.startsWith("https://search.clinicalgenome.org/kb/gene-validity/" + id + ":")) :
                    url.startsWith("https://www.ebi.ac.uk/gwas/studies/GCST"));
            }
        }
    }
});

test("Show distinct inheritance assessments and collapse repeated study URLs", () => {
    const rows = [{source:"ClinGen", type:"AD", url:"a"}, {source:"ClinGen", type:"AR", url:"b"},
        {source:"GWAS", url:"c"}, {source:"GWAS", url:"c"}];
    assert.deepEqual(clinicalLinks(rows).map(row=>row[0]), ["ClinGen (AD)", "ClinGen (AR)", "GWAS"]);
});
