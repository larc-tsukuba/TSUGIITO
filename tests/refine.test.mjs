import {test} from "node:test";
import assert from "node:assert/strict";
import {readFilters, restrictRows, optionsFor} from "../docs/refine.js";
import {searchCatalog} from "../docs/catalog.js";

const card=(id,left,right,mp="M1")=>({
    card_id:id,unknown_gene:left,known_gene:right,mp_term_id:mp,mp_term_name:"name "+mp
});
const cards=[card("z","A","B"),card("a","B","C","M2"),card("k","C","A")];
const item={id:"D",name:"Disease",matches:new Map([["A",[]],["B",[]]])};
const context={
    genes:new Set(["a","b"]),
    disease:key=>key==="D"?item:null,
    terms:key=>new Set(key==="term:M1"?["M1"]:[]),
    levels:{levels:{M1:{top:["T"]},M2:{top:["T"]}},names:{T:"Top"}},
    human:{byMouse:new Map([["A",[item]],["B",[item]]]),entries:new Map([["D",item]])},
    classes:{groups:new Map()}
};
const selected=filters=>restrictRows(cards,filters,context).map(c=>c.card_id);

test("A shared pair appears once, and either of the selected genes may match each role",()=>{
    assert.deepEqual(selected({}),["z","a","k"]);
    assert.deepEqual(selected({role:"impc"}),["z","a"]);
    assert.deepEqual(selected({role:"mgi"}),["z","k"]);
    assert.deepEqual(selected({gene:"A",role:"mgi"}),["k"]);
    assert.deepEqual(selected({gene:"A"}),["z","k"]);
});
test("Result filters intersect and preserve upstream order, including for unavailable links",()=>{
    assert.deepEqual(selected({mp:"term:M1",disease:"D"}),["z","k"]);
    assert.deepEqual(selected({gene:"C",mp:"term:M1",disease:"D"}),["k"]);
    assert.deepEqual(selected({disease:"invalid"}),[]);
    assert.deepEqual(selected({mp:"term:X"}),[]);
});
test("Counts include all rows, deduplicate shared links and omit empty categories",()=>{
    const count=kind=>Object.fromEntries(optionsFor(kind,cards,context).map(o=>[o.key,o.n]));
    assert.deepEqual(count("disease"),{D:3});
    assert.deepEqual(count("mp"),{"term:M1":2,"top:T":3,"term:M2":1});
    assert.deepEqual(count("gene"),{A:2,B:2,C:2});
});
test("The homepage index keeps findings without partners but only counts eligible cards",async()=>{
    const data={
        "idx":[...cards,{...card("u","E","F"),impc_recheck:"undecided"},{...card("h","C","D"),known_rule:"any"}],
        "hypothesis_levels.json":context.levels
    };
    const result=await searchCatalog(async key=>data[key]??{genes:[["G"]]},
        {version:"v",sets:[{name:"cards",index:"idx"}]});
    const genes=new Map(result.genes);
    assert.equal(genes.has("E"),false);
    assert.deepEqual(genes.get("G"),[0,0,0]);
    assert.deepEqual(genes.get("C"),[1,1,1]);
    assert.equal(result.phenotypes.find(x=>x[0]==="T")[3],3);
});

import {readFileSync} from "node:fs";
import {extendDiseases, extendClasses, indexDiseases, indexClasses, diseaseCounts} from "../docs/disease.js";
import {diseaseIcon, featured, categoryOrder} from "../docs/disease-icons.js";

test("Browse by clinical category without splitting diabetes or changing Mondo membership",()=>{
    const read=name=>JSON.parse(readFileSync(new URL("../docs/data/"+name,import.meta.url)));
    const ext=read("disease_extension.json");
    const human=indexDiseases(extendDiseases(read("disease.json"),ext));
    const {groups,categories}=indexClasses(extendClasses(read("disease_classes.json"),ext),human);
    const diabetes=groups.get("group:TSUGIITO:diabetes");
    const metabolic=groups.get("group:TSUGIITO:metabolic");
    const mondo=groups.get("group:MONDO:0005066");
    const kidney=groups.get("group:MONDO:0002118");
    assert.ok(!categories.includes(diabetes.id));
    assert.ok(metabolic.children.includes(diabetes.id));
    assert.deepEqual(metabolic.ids,new Set([...diabetes.ids,...mondo.ids]));
    assert.deepEqual(mondo.ids,new Set(ext.tree.nodes["MONDO:0005066"].ids));
    assert.deepEqual(kidney.ids,new Set(ext.tree.nodes["MONDO:0002118"].ids));
    assert.ok(kidney.ids.has("MONDO:0005300"));
    const cards=read("manifest.json").sets.flatMap(s=>read(s.index))
        .filter(c=>c.impc_recheck!=="undecided" && c.known_rule!=="any");
    const count=diseaseCounts(cards,human);
    for (const id of featured.keys()) assert.ok(categories.includes(id));
    const ordered = categoryOrder(categories);
    assert.deepEqual(ordered.diseases.slice(0,featured.size), [...featured.keys()]);
    assert.deepEqual(ordered.phenotypes.slice(0,6), [
        "MP:0005381","MP:0005385","MP:0005376","MP:0005379","MP:0005388","MP:0005397"
    ]);
    assert.equal(new Set(ordered.phenotypes).size,featured.size);
    assert.deepEqual(new Set(ordered.diseases),new Set(categories));
    const catalog = read("search-index.json");
    assert.deepEqual(catalog.diseaseCategories,categories.map(id=>[id,groups.get(id).name]));
    for (const id of ordered.phenotypes) {
        assert.ok(catalog.phenotypes.some(([key,,level])=>key===id && level==="top"));
    }
    for (const id of categories) {
        assert.match(diseaseIcon(id),/^<svg/);
        assert.ok(count(groups.get(id))>0);
    }
    assert.equal(count(diabetes),991);
    assert.equal(count(mondo),7239);
    assert.equal(count(kidney),2200);
});

test("Multiple values round-trip as repeated parameters, including old single-filter links",()=>{
    const params=new URLSearchParams("filter-gene=B&filter-gene=A&filter-gene=B&filter-role=impc&filter-mp=term%3AM1&filter-disease=D");
    assert.deepEqual(readFilters(params),{gene:["B","A"],role:"impc",mp:["term:M1"],disease:["D"]});
    assert.deepEqual(readFilters(new URLSearchParams("filter-gene=A&filter-role=other")),{gene:["A"]});
});

test("Alternatives share one row even when both genes and more than one disease match",()=>{
    const ctx={...context,
        terms:key=>new Set([key.slice(5)]),
        disease:key=>({matches:new Map([[key,[]]])})};
    const select=filters=>restrictRows(cards,filters,ctx).map(c=>c.card_id);
    assert.deepEqual(select({gene:["A","B"]}),["z","a","k"]);
    assert.deepEqual(select({gene:["A","B"],role:"impc"}),["z","a"]);
    assert.deepEqual(select({gene:["A","B"],role:"mgi"}),["z","k"]);
    assert.deepEqual(select({disease:["A","C"],mp:["term:M1","term:M2"]}),["z","a","k"]);
    assert.deepEqual(select({disease:["A","C"],mp:["term:M1"],gene:["C"]}),["k"]);
});

test("Diabetes type 1 and type 2 overlap and retain the underlying order",()=>{
    const read=name=>JSON.parse(readFileSync(new URL("../docs/data/"+name,import.meta.url)));
    const human=indexDiseases(extendDiseases(read("disease.json"),read("disease_extension.json")));
    const all=read("manifest.json").sets.flatMap(s=>read(s.index))
        .filter(c=>c.impc_recheck!=="undecided" && c.known_rule!=="any");
    const ctx={disease:id=>human.entries.get(id),terms:token=>new Set([token.slice(5)])};
    const a="MONDO:0005147",b="MONDO:0005148";
    const ids=id=>new Set(restrictRows(all,{disease:[id]},ctx).map(c=>c.card_id));
    const A=ids(a),B=ids(b);
    assert.equal(A.size,41);
    assert.equal(B.size,367);
    const both=restrictRows(all,{disease:[a,b]},ctx);
    assert.equal(both.length,407);
    assert.deepEqual(both,all.filter(c=>A.has(c.card_id)||B.has(c.card_id)));
    const glucose=restrictRows(all,{disease:[b],mp:["term:MP:0005291"]},ctx);
    assert.equal(glucose.length,6);
    assert.deepEqual(restrictRows(glucose,{gene:["Gipr"]},ctx).map(c=>c.card_id),["M013769"]);
});

import {tokenizeExpression, parseExpression, indexSearch as indexedQuery} from "../docs/disease.js";
test("edited groups preserve term IDs, nested logic and card order",()=>{
    const names=new Map([["a","Maf"],["b","F2"],["c","hydrocephaly"],["d","2-methylbutyryl-CoA dehydrogenase deficiency"]]);
    const tree=text=>parseExpression(tokenizeExpression(text,names),new Set(names.keys()));
    const find=indexedQuery(cards);
    const fields=[{kind:"gene",choices:[{key:"a",keys:["a"]},{key:"b",keys:["c"]}]},
        {kind:"phenotype",choices:[{key:"c",keys:["M1"]}]},{kind:"disease",choices:[{key:"d",keys:["b"]}]}];
    const run=q=>find(fields,"AND",tree(q)).map(x=>x.card.card_id);
    const d=names.get("d");
    assert.deepEqual(run("(Maf OR F2) AND hydrocephaly AND "+d),["z"]);
    assert.deepEqual(run("Maf OR (F2 AND hydrocephaly) OR "+d),["z","a","k"]);
    assert.throws(()=>tree("(Maf AND F2"));
    assert.throws(()=>tree("Maf OR F2"));
    assert.throws(()=>tree("Maf OR unknown"));
});

test("Candidate counts use the selected side of the narrower disease or group",()=>{
    const left={id:"L",name:"Left",matches:new Map([["A",[]]])};
    const parent={id:"P",name:"Parent",children:["G"],ids:["D","L"]};
    const group={...parent,id:"G",children:[]};
    const ctx={...context,parent,classes:{groups:new Map([["G",group]])},
        human:{entries:new Map([["D",item],["L",left]])}};
    const counts=side=>Object.fromEntries(optionsFor("disease",cards,{...ctx,side}).map(o=>[o.key,o.n]));
    assert.deepEqual(counts("All"),{D:3,L:2,G:3});
    assert.deepEqual(counts("Both"),{D:1,G:1});
    assert.deepEqual(counts("IMPC only"),{D:1,G:1,L:1});
    assert.deepEqual(counts("MGI only"),{D:1,G:1,L:1});
});

test("Gene candidates respect the selected gene role",()=>{
    for (const role of ["impc","mgi"]) {
        const visible=cards.slice(0,2);
        const choices=optionsFor("gene",visible,context,role);
        assert.deepEqual(choices.map(o=>o.key),role==="impc"?["A","B"]:["B","C"]);
        for (const {key,n} of choices) {
            assert.equal(n,restrictRows(visible,{gene:[key],role},context).length);
        }
    }
});

import {paperSteps} from "../docs/refine.js";
test("Paper-count links carry one threshold per side and reject any other value",()=>{
    const read=query=>readFilters(new URLSearchParams(query));
    assert.deepEqual(paperSteps,[10,20,100]);
    assert.deepEqual(read("filter-papers-impc=10&filter-papers-mgi=100"),
        {"papers-impc":"10","papers-mgi":"100"});
    assert.deepEqual(read("filter-papers-impc=20"),{"papers-impc":"20"});
    for (const bad of ["","0","5","15","abc","-10","1e1"]) {
        assert.deepEqual(read("filter-papers-impc="+encodeURIComponent(bad)),{},bad);
    }
});

test("Each side is filtered by its own gene's papers and the two conditions intersect",()=>{
    const totals={"MGI:1":5,"MGI:2":15,"MGI:3":150};
    const row=(id,left,right)=>({card_id:id,unknown_gene:"U"+left,known_gene:"K"+right,
        unknown_mgi:"MGI:"+left,known_mgi:"MGI:"+right,mp_term_id:"M1",mp_term_name:"name M1"});
    // one group of the phenotype view: the same IMPC gene and phenotype, three linked MGI genes
    const group=[row("g1",2,3),row("g2",2,2),row("g3",2,1),row("g4",2,9)];
    const ctx={...context,papers:id=>totals[id] ?? 0};
    const ids=filters=>restrictRows(group,filters,ctx).map(c=>c.card_id);
    assert.deepEqual(ids({}),["g1","g2","g3","g4"]);
    assert.deepEqual(ids({"papers-impc":"10"}),["g1","g2","g3","g4"]);
    assert.deepEqual(ids({"papers-impc":"20"}),[]);
    // part of a group may go: the rows that stay keep their order
    assert.deepEqual(ids({"papers-mgi":"10"}),["g1","g2"]);
    assert.deepEqual(ids({"papers-mgi":"100"}),["g1"]);
    assert.deepEqual(ids({"papers-impc":"10","papers-mgi":"100"}),["g1"]);
    assert.deepEqual(ids({"papers-impc":"20","papers-mgi":"10"}),[]);
    // a gene with no published total counts as no papers, and an empty value filters nothing
    assert.deepEqual(ids({"papers-mgi":""}),["g1","g2","g3","g4"]);
    assert.deepEqual(restrictRows(group,{"papers-mgi":"10"},{...context,papers:undefined}),[]);
});

test("Every card the released data keeps meets the threshold on both sides, and All keeps all of them",()=>{
    const read=name=>JSON.parse(readFileSync(new URL("../docs/data/"+name,import.meta.url)));
    const topics=read("research_topics.json");
    const all=read("manifest.json").sets.flatMap(s=>read(s.index))
        .filter(c=>c.impc_recheck!=="undecided" && c.known_rule!=="any");
    const ctx={papers:id=>topics.genes[id]?.[0] ?? 0,
        terms:token=>new Set([token.slice(5)]),disease:id=>null};
    assert.deepEqual(restrictRows(all,{"papers-impc":"","papers-mgi":""},ctx),all);
    for (const step of paperSteps) {
        for (const [kind,side] of [["papers-impc","unknown"],["papers-mgi","known"]]) {
            const kept=restrictRows(all,{[kind]:String(step)},ctx);
            assert.ok(kept.length && kept.length<all.length,`${kind} ${step}: ${kept.length}`);
            for (const card of kept) assert.ok(ctx.papers(card[side+"_mgi"])>=step);
            assert.deepEqual(kept,all.filter(c=>ctx.papers(c[side+"_mgi"])>=step));
        }
    }
    const both=restrictRows(all,{"papers-impc":"10","papers-mgi":"100"},ctx);
    assert.deepEqual(both,restrictRows(restrictRows(all,{"papers-impc":"10"},ctx),{"papers-mgi":"100"},ctx));
});
