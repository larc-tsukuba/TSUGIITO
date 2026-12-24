import {test} from "node:test";
import assert from "node:assert/strict";
import {floxStatus, floxExample, prioritizedCrosses} from "../docs/card-view.js";

const stock = (allele, strain = "", states = ["sperm"]) => ["", "", "", states, strain, "", allele];
const first = stock("Ttn<tm1a(EUCOMM)Wtsi>");
const direct = stock("Ttn<em2Cya>", "C57BL/6JCya-[Ttn<em1flox>]/Cya");
const converted = stock("Gene<tm1c(KOMP)Wtsi>");
const other = stock("Gene<tm1.1Lab>");

test("prefer a named floxed stock even after the first three entries", () => {
    const rows = [first, other, stock("Gene<tm1a(KOMP)Mbp>"), direct, converted];
    assert.equal(floxExample(rows), direct);
    assert.equal(floxExample([converted, direct]), converted);
    assert.equal(floxStatus(stock("Gene<em1(flox)Lab>")), "floxed");
    assert.equal(floxStatus(stock("Gene<tm1a(EUCOMM)Wtsi>", "flox candidate")), "knockout-first");
    assert.equal(rows[0], first);
});

test("distinguish conversion, missing annotation and unavailable material", () => {
    assert.equal(floxStatus(floxExample([first])), "knockout-first");
    assert.equal(floxStatus(floxExample([other])), "unconfirmed");
    assert.equal(floxExample([stock("Gene<tm1c(KOMP)Wtsi>", "", ["archived"]), first]), first);
    assert.equal(floxExample([stock("Gene<tm1a(KOMP)Wtsi>", "", ["ES Cell"])]), undefined);
    assert.equal(floxExample([stock("", "flox"), direct]), direct);
    assert.equal(floxExample([]), undefined);
});

function pairCard() {
    const a = {label:"A −/−", mgi:"a"};
    const b = {label:"B −/−", mgi:"b"};
    const global = {
        parts:["Cross ", a, " with ", b, " and score Trait in each littermate genotype: wild type, both single mutants and the double mutant."],
        outcomes:["global"]
    };
    const tissue = {
        parts:["Cross ", a, " with ", {...b, label:"B fl/fl"}, " and a tissue Cre line, then score Trait in the double mutant and in the tissue knockout alone."],
        outcomes:["tissue"]
    };
    const extra = {parts:["Compare ", {label:"Tg(A)",mgi:"a"}, " with wild type."]};
    return {unknown_gene:"A", known_gene:"B", unknown_mgi:"a", known_mgi:"b", designs:[tissue,global,extra]};
}

for (const [name, rows, labels] of [
    ["both", {a:[first,direct],b:[converted]}, ["A fl/fl","B fl/fl"]],
    ["IMPC only", {a:[direct],b:[first]}, ["B −/−","A fl/fl"]],
    ["MGI only", {a:[other],b:[converted]}, ["A −/−","B fl/fl"]],
    ["neither", {a:[first],b:[other]}, ["A −/−","B −/−"]]
]) {
    test("select the first knockout comparison by floxed stock availability: " + name, () => {
        const card=pairCard(), before=structuredClone(card);
        const out=prioritizedCrosses(card,id=>rows[id]);
        const parts=out[0].parts;
        assert.deepEqual(parts.filter(p=>p.mgi).map(p=>p.label),labels);
        assert.equal(parts.at(-1).includes("a tissue Cre line"),name!=="neither");
        assert.match(parts.at(-1),/score Trait/);
        assert.deepEqual(out[0].outcomes,["global"]);
        assert.equal(out.at(-1),card.designs.at(-1));
        assert.equal(out.filter(d=>d===card.designs[1]).length,1);
        assert.deepEqual(card,before);
    });
}

test("preserve zygosity, absent designs and missing global knockout records", () => {
    const card=pairCard();
    card.designs[1].parts[1].label="A +/−";
    assert.equal(prioritizedCrosses(card,()=>[direct])[0].parts[1].label,"A fl/+");
    const only={parts:["IMSR lists no global knockout line for B. ", {label:"B fl/fl",mgi:"b"},
        " and a tissue Cre line, cross them with ",{label:"A −/−",mgi:"a"},", then compare Trait across all four groups."]};
    card.designs=[only];
    assert.deepEqual(prioritizedCrosses(card,id=>id==="a"?[direct]:[first]),[only]);
    const out=prioritizedCrosses(card,()=>[direct]);
    assert.equal(out.length,1);
    assert.equal(out[0].parts[1].label,"A fl/fl");
    assert.equal(out[0].parts[3].label,"B fl/fl");
    assert.match(out[0].parts.at(-1),/Cre line, then compare Trait/);
    assert.deepEqual(prioritizedCrosses({...card,designs:[]},()=>[direct]),[]);
});
