// Run with node --test tests/disease_browse.test.mjs
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {indexDiseases, indexClasses, groupMatches, matchingCards, diseaseCounts, suggest} from "../docs/disease.js";

const load = file => JSON.parse(readFileSync(new URL("../docs/data/" + file, import.meta.url)));
const human = indexDiseases(load("disease.json"));
const tree = load("disease_classes.json");
const classes = indexClasses(tree, human);
const diabetes = classes.groups.get("group:ORPHA:101952");
const cards = load("manifest.json").sets.flatMap(s => load(s.index)).filter(c => c.impc_recheck !== "undecided");

test("The diabetes group can be found before picking a specific disease", () => {
    assert.equal(tree.version, human.version);
    assert.equal(classes.paths.size, classes.groups.size);
    assert.equal(suggest(classes.groups,"diabetes mellitus")[0].entry, diabetes);
    for (const type of [1,2]) {
        const [hit] = suggest(classes.groups, "type " + type + " diabetes");
        assert.equal(hit.entry.name, "Rare diabetes mellitus type " + type);
    }
    assert.ok(classes.groups.get("group:ORPHA:97978").children.includes(diabetes.id));
    assert.equal(diabetes.ids.size, 32);
    assert.ok(diabetes.ids.has("ORPHA:99885"));
    assert.equal(diabetes.children.length, 5);
    assert.equal(new Set(classes.categories.flatMap(key => [...classes.groups.get(key).ids])).size,3342);
    assert.equal(human.entries.size,3351);
});

test("Group counts equal the union of individual matches, preserving original order", () => {
    const group = groupMatches(diabetes,human.entries);
    for (const visible of [cards.filter(c => c.known_rule !== "any"), cards]) {
        const union = new Set();
        for (const id of diabetes.ids) {
            for (const {card} of matchingCards(human.entries.get(id),visible)) union.add(card.card_id);
        }
        const count = diseaseCounts(visible,human);
        assert.equal(count(diabetes),union.size);
        assert.equal(count(diabetes),visible === cards ? 925 : 771);
        assert.deepEqual(matchingCards(group,visible).map(row => row.card),
            visible.filter(card => union.has(card.card_id)));
        if (visible !== cards) assert.equal(count(human.entries.get("ORPHA:99885")),156);
    }
});

test("Both genes may match different members without assigning either disease to both genes", () => {
    const entries = new Map(["A","B"].map(id => [id,{id,matches:new Map([[id,[]]])}]));
    const group = groupMatches({id:"group",ids:new Set(["A","B"])},entries);
    const pair = [{card_id:"1",unknown_gene:"A",known_gene:"B"}];
    assert.equal(matchingCards(group,pair)[0].side,"Both");
    assert.equal(matchingCards(entries.get("A"),pair)[0].side,"IMPC only");
    assert.equal(matchingCards(entries.get("B"),pair)[0].side,"MGI only");
    assert.equal(diseaseCounts(pair,{entries})(group),1);
});
