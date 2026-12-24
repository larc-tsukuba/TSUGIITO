import {siteManifest} from "./site.js?v=8";
import {featured,diseaseIcon,categoryOrder} from "./disease-icons.js";
import {organIcon} from "./organs.js";
import {extendDiseases,extendClasses,indexDiseases,indexClasses,suggest} from "./disease.js";
import {searchCatalog} from "./catalog.js";

const get = id => document.getElementById(id);
const json = async path => {
    const res = await fetch("data/" + path, {cache:"no-cache"});
    if (!res.ok) throw Error(path);
    return res.json();
};
const count = n => n.toLocaleString("en-US");
const results = hash => "results.html#" + hash;
const link = (name,url) => {
    const a = document.createElement("a");
    a.textContent = name;
    a.href = url;
    return a;
};
function legacy() {
    if (/^#(?:gene|phenotype|disease|diseaseGroup|card|op|must|level|all)=/.test(location.hash)) {
        location.replace(results(location.hash.slice(1)));
    }
}
window.addEventListener("hashchange",legacy);
legacy();
// Start a paired tile with a visible, removable filter on the other dimension.
const pairs=categoryOrder([...featured.keys()]);
// The current digestive and respiratory categories have no cards in common.
const emptyPairs=new Set(["MP:0005381","MP:0005388"]);
const clinicalPairs=new Map(pairs.phenotypes.flatMap((mp,i)=>emptyPairs.has(mp)?[]:[[mp,pairs.diseases[i]]]));
const pairedMp=new Map([...clinicalPairs].map(([mp,id])=>[id,mp]));
const catalog = siteManifest.then(async manifest => {
    if (!manifest) throw Error("manifest.json");
    const compact = await json("search-index.json").catch(()=>null);
    const data = compact?.version === manifest.version ? compact : await searchCatalog(json,manifest);
    const genes = new Map(data.genes.map(([name,n])=>[name.toLowerCase(),{name,n}]));
    const phenotypes = data.phenotypes.map(([id,name,level,n]) => ({
        id, name:name.replace(/ phenotype$/, ""), level, detail:({top:"Category",mid:"Subcategory",term:"Phenotype"})[level] +
            " · " + count(n) + " cards", url:results("phenotype="+id+"&level="+level)
    }));
    const top = phenotypes.filter(x=>x.level==="top").sort((a,b)=>a.name.localeCompare(b.name,"en"));
    const preferred = categoryOrder((data.diseaseCategories ?? [...featured]).map(([id])=>id)).phenotypes;
    const tiles = [...new Set([...preferred.map(k=>top.find(x=>x.id===k)).filter(Boolean),...top])];
    for (const item of tiles) {
        const disease=clinicalPairs.get(item.id);
        const a=link("",item.url+(disease?"&filter-disease="+encodeURIComponent(disease):""));
        a.innerHTML=organIcon(item.id,36);
        const name=document.createElement("span");
        name.textContent=item.name.replaceAll("/", "/\u200b");
        a.append(name);
        a.title=disease ? "Filter by "+featured.get(disease) : item.detail;
        get("organs").append(a);
    }
    if (data.diseaseCategories) showCategories(data.diseaseCategories);
    else diseaseData();
    get("organs").removeAttribute("aria-busy");
    return {genes,phenotypes};
}).catch(()=>{
    get("organs").textContent="Search data unavailable. Reload to retry.";
    get("organs").removeAttribute("aria-busy");
    diseaseData();
    return null;
});
const diseaseGrid=get("disease-categories");
const diseaseTile=(id,label,title=label)=>{
    const mp=pairedMp.get(id);
    const a=link("",results("diseaseGroup="+encodeURIComponent(id.slice(6))+
        (mp?"&filter-mp="+encodeURIComponent("top:"+mp):"")));
    a.innerHTML=diseaseIcon(id);
    const span=document.createElement("span");
    span.textContent=label;
    a.title=title;
    a.append(span);
    return a;
};
for (const [id,name] of featured) diseaseGrid.append(diseaseTile(id,name));
function showCategories(labels) {
    if (!diseaseGrid.hasAttribute("aria-busy")) return;
    const names = new Map(labels);
    for (const id of categoryOrder([...names.keys()]).diseases) {
        if (!featured.has(id)) diseaseGrid.append(diseaseTile(id,names.get(id)));
    }
    diseaseGrid.removeAttribute("aria-busy");
}
let diseaseRequest;
function diseaseData() {
    return diseaseRequest ??= Promise.all(["disease.json","disease_extension.json","disease_classes.json"].map(json))
        .then(([base,extra,tree])=>{
            const human=indexDiseases(extendDiseases(base,extra));
            if (tree.version!==human.version) throw Error('Incompatible disease data');
            const {groups,categories}=indexClasses(extendClasses(tree,extra),human);
            const entries=new Map([...groups,...human.entries]);
            const href=id=>results(id.startsWith("group:") ? "diseaseGroup="+encodeURIComponent(id.slice(6)) : "disease="+encodeURIComponent(id));
            showCategories(categories.map(id=>[id, groups.get(id).name]));
            return {entries,href};
        }).catch(()=>{
            const note=document.createElement("span");
            note.textContent="Disease data unavailable. Reload to retry.";
            diseaseGrid.append(note);
            diseaseGrid.removeAttribute("aria-busy");
            return null;
        });
}
function options(kind,data,term) {
    const q=term.toLowerCase();
    if (kind==="disease") return suggest(data.entries,q).slice(0,24).map(({entry,rank,alias})=>({
        name:entry.name, url:data.href(entry.id), rank,
        detail:(entry.ids ? count(entry.ids.size)+" diseases" : entry.id)+(alias ? " · "+alias : "")
    }));
    if (kind==="gene") {
        const ids=[...new Set(q.split(/[\s,;、，]+/u).filter(Boolean))];
        if (ids.length>1) {
            if (ids.some(k=>!data.genes.has(k))) return [];
            const names=ids.map(k=>data.genes.get(k).name);
            return [{name:names.join(" OR "),rank:0,detail:"Any of these genes",url:results(names.map(n=>"gene="+encodeURIComponent(n)).join("&"))}];
        }
        return [...data.genes].filter(([key])=>key.startsWith(q)).map(([key,{name,n}])=>({
            name, rank:key===q?0:1, url:results("gene="+encodeURIComponent(name)),
            detail:"IMPC "+count(n[0])+" · MGI "+count(n[1])+(n[2] ? " · "+count(n[2])+" hidden" : "")
        })).sort(order).slice(0,24);
    }
    return data.phenotypes.map(item=>{
        const name=item.name.toLowerCase(), id=item.id.toLowerCase();
        return {...item,rank:name===q||id===q ? 0 : name.startsWith(q)||id.startsWith(q) ? 1 : name.includes(q) ? 2 : 3};
    }).filter(item=>item.rank<3).sort(order).slice(0,24);
}
function order(a,b) { return a.rank-b.rank || a.name.localeCompare(b.name,"en"); }
for (const form of document.querySelectorAll(".entry")) {
    const input=form.querySelector("input"), list=form.querySelector("ul");
    const kind=form.dataset.kind;
    let highlighted=-1, revision=0, choices=[];
    function close() {
        revision++;
        list.hidden=true;
        highlighted=-1;
        input.setAttribute("aria-expanded","false");
        input.removeAttribute("aria-activedescendant");
    }
    async function search(submit=false) {
        const term=input.value.trim();
        choices=[];
        close();
        const token=revision;
        if (!term) return;
        list.hidden=false;
        list.textContent="Loading…";
        if (input.getBoundingClientRect().bottom > innerHeight - 170)
            input.scrollIntoView({block:"center"});
        input.setAttribute("aria-expanded","true");
        const data=await (kind==="disease"?diseaseData():catalog);
        if (token!==revision) return;
        if (!data) { list.textContent="Search unavailable. Reload to retry."; return; }
        choices=options(kind,data,term);
        if (!choices.length) { list.textContent="No match. Check the spelling or ID."; return; }
        const exact=choices.filter(x=>x.rank===0);
        if (submit && (choices.length===1 || exact.length===1)) {
            location.assign((exact[0]||choices[0]).url);
            return;
        }
        list.replaceChildren(...choices.map(({name,url,detail},i)=>{
            const li=document.createElement("li"), a=link(name,url), note=document.createElement("small");
            li.id=kind+"-item-"+i;
            li.setAttribute("role","option");
            li.setAttribute("aria-selected","false");
            a.tabIndex=-1;
            note.textContent=detail;
            a.append(note);
            li.append(a);
            return li;
        }));
    }
    form.onsubmit=event=>{event.preventDefault();search(true);};
    input.oninput=()=>search();
    input.onfocus=()=>{if(kind==="disease") diseaseData();search();};
    input.onclick=()=>{if(list.hidden) search();};
    form.addEventListener("focusout",event=>{if (!form.contains(event.relatedTarget)) close();});
    document.addEventListener("pointerdown",event=>{if (!form.contains(event.target)) close();});
    list.onmousedown=event=>event.preventDefault();
    input.onkeydown=event=>{
        if (event.isComposing || list.hidden) return;
        if(event.key==="Escape") { close(); return; }
        if(event.key==="Enter" && highlighted>=0) { event.preventDefault(); location.assign(choices[highlighted].url); return; }
        const step=event.key==="ArrowDown"?1:event.key==="ArrowUp"?-1:0;
        if (!step||!choices.length||!list.children.length) return;
        event.preventDefault();
        highlighted=highlighted<0?(step>0?0:choices.length-1):(highlighted+step+choices.length)%choices.length;
        [...list.children].forEach((li,i)=>li.setAttribute("aria-selected",String(i===highlighted)));
        input.setAttribute("aria-activedescendant",list.children[highlighted].id);
        list.children[highlighted].scrollIntoView({block:"nearest"});
    };
}
window.addEventListener("pageshow",()=>{
    let pins=[];
    try { pins=JSON.parse(localStorage.getItem("tsugiito-pinned-cards")||"[]"); } catch {}
    const links=get("saved");
    links.hidden=!Array.isArray(pins)||!pins.length;
    if (!links.hidden) {
        links.querySelector("summary").textContent="Pinned cards ("+pins.length+")";
        links.querySelector("div").replaceChildren(...pins.map(p=>link(p.unknown_gene+" × "+p.known_gene+" · "+p.mp_term_name,results("card="+encodeURIComponent(p.id)))));
    }
});
