import {diseaseCounts, normalize} from "./disease.js";

const fields = [["mp","Phenotype"],["disease","Disease"],["gene","Gene"]];
export const listOf = value => Array.isArray(value) ? value : value ? [value] : [];

// A lower bound on the papers of one side's gene, kept for the IMPC side and the MGI side apart. The number is the
// papers of the gene with MeSH terms, the denominator of the Research topics column. Filtering keeps scores and card content fixed.
// The results view ranks pairs using the remaining partners. A side without a published total counts as no papers.
export const paperSteps = [10,20,100];
export const paperFields = [["papers-impc","IMPC gene papers","unknown"],["papers-mgi","MGI gene papers","known"]];
const paperTotal = (card, side, context) => context.papers?.(card[side+"_mgi"]) ?? 0;
const paperFloor = (filters, kind) => Number(filters[kind]) || 0;

export function readFilters(params) {
    const values = {};
    for (const [kind] of fields) {
        const keys = [...new Set(params.getAll("filter-"+kind).filter(Boolean))];
        if (keys.length) values[kind] = keys;
    }
    const role = params.get("filter-role");
    if (["impc","mgi"].includes(role)) values.role = role;
    for (const [kind] of paperFields) {
        const value = params.get("filter-"+kind);
        if (paperSteps.some(step => String(step) === value)) values[kind] = value;
    }
    return values;
}

export function diseaseGenes(ids, context) {
    const matches = new Set();
    for (const id of listOf(ids)) {
        const item = context.disease(id);
        if (item) for (const gene of item.matches.keys()) matches.add(gene);
    }
    return matches;
}

// Alternatives within a facet, intersection across facets. Keep the original
// card sequence even when both genes or several selected terms match one card.
export function restrictRows(cards, filters, context) {
    const {gene, role, mp, disease} = filters;
    const mpIds = mp ? new Set(listOf(mp).flatMap(token=>[...context.terms(token)])) : null;
    const matches = disease ? diseaseGenes(disease,context) : null;
    const targets = gene ? new Set(listOf(gene).map(name=>name.toLowerCase())) : context.genes;
    const floors = paperFields.map(([kind,,side])=>[paperFloor(filters,kind),side]).filter(([floor])=>floor);
    if (!mp && !disease && !gene && !role && !floors.length) return cards;
    return cards.filter(c => {
        for (const [floor,side] of floors) if (paperTotal(c,side,context) < floor) return false;
        if (mp && !mpIds.has(c.mp_term_id)) return false;
        if (disease && !matches.has(c.unknown_gene) && !matches.has(c.known_gene)) return false;
        if (!gene && !role) return true;
        const left = targets.has(c.unknown_gene.toLowerCase());
        const right = targets.has(c.known_gene.toLowerCase());
        return role === "impc" ? left : role === "mgi" ? right : left || right;
    });
}

function tally(map, key, name, detail = "") {
    if (!map.has(key)) map.set(key, {key,name,detail,n:0});
    map.get(key).n++;
}
export function optionsFor(kind, cards, context, role) {
    const values = new Map();
    if (kind === "disease") {
        const {human, classes, parent} = context;
        if (!human || !classes) return [];
        const count = diseaseCounts(cards, human, context.side);
        const ids = new Set();
        if (parent) {
            for (const id of [...parent.children, ...parent.ids]) ids.add(id);
        } else {
            for (const c of cards) for (const gene of [c.unknown_gene,c.known_gene]) {
                for (const item of human.byMouse.get(gene) || []) ids.add(item.id);
            }
            for (const key of classes.groups.keys()) ids.add(key);
        }
        for (const id of ids) {
            const item = classes.groups.get(id) || human.entries.get(id);
            if (!item) continue;
            const n = count(item);
            if (!n) continue;
            const priority = parent?.id === "group:TSUGIITO:metabolic" && id === "group:TSUGIITO:diabetes" ? 4 :
                ["group:TSUGIITO:diabetes","group:TSUGIITO:metabolic"].includes(parent?.id) &&
                ["MONDO:0005147","MONDO:0005148"].includes(id) ? 3 : 0;
            values.set(id,{key:id, name:item.name, n, detail:item.ids ? "Disease group" : item.id,
                keys:item.keys, priority:priority || (parent?.children.includes(id) ? 1 : 0)});
        }
    } else if (kind === "mp") {
        for (const c of cards) {
            const id = c.mp_term_id;
            tally(values, "term:"+id, c.mp_term_name, id);
            for (const level of ["top","mid"]) {
                for (const key of context.levels.levels[id]?.[level] || []) {
                    tally(values,level+":"+key,context.levels.names[key]||key,level==="top"?"Category":"Subcategory");
                }
            }
        }
    } else {
        for (const c of cards) {
            if (role!=="mgi") tally(values,c.unknown_gene,c.unknown_gene);
            if (role!=="impc" && (role==="mgi" || c.known_gene!==c.unknown_gene)) tally(values,c.known_gene,c.known_gene);
        }
        for (const item of values.values()) item.priority = Number(context.genes.has(item.key.toLowerCase()));
    }
    return [...values.values()].sort((a,b)=>(b.priority||0)-(a.priority||0)||b.n-a.n||a.name.localeCompare(b.name,"en"));
}

const number = n => n.toLocaleString("en-US");
const node = (tag, text, cls="") => {
    const element=document.createElement(tag);
    element.className=cls;
    element.textContent=text;
    return element;
};
const button = (label, run) => {
    const b = node("button",label);
    b.type="button";
    b.onclick=run;
    return b;
};

// Every choice in the More filters panel has one shape: a heading, then full-width rows that carry the count in a
// column of their own on the right. It is the row of the Phenotype, Disease and Gene lists, so the whole filter bar
// reads the same way. Only one option of a block can hold at a time, hence radio buttons.
function facetBlock(label) {
    const section=node("section","","facet");
    section.append(node("h3",label,"facet-heading"));
    const list=node("div","","segmented facet-options");
    list.setAttribute("role","group");
    list.setAttribute("aria-label",label);
    section.append(list);
    return {section,list};
}
function facetOption(list, name, label, count, picked, pick, fixed=false) {
    const row=button("",pick);
    row.append(node("span",label),node("small",number(count)));
    row.setAttribute("aria-pressed",String(picked));
    row.setAttribute("aria-label",label+", "+number(count)+(count===1?" card":" cards"));
    row.disabled=!count && !fixed && !picked;
    list.append(row);
    return row;
}


function searchOptions(items, query) {
    const q=normalize(query);
    if (!q) return items;
    const buckets=[[],[],[]];
    for (const item of items) {
        const words=[item.name,item.key,...(item.keys||[])].map(normalize);
        const rank=words.some(w=>w===q)?0:words.some(w=>w.startsWith(q))?1:words.some(w=>w.includes(q))?2:-1;
        if (rank>=0) buckets[rank].push(item);
    }
    return buckets.flat();
}

const filterIcons = {
    disease: "M6 3H4v5a5 5 0 0 0 10 0V3h-2M9 13v2a5 5 0 0 0 10 0v-3M21.5 9.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Z",
    mp: "M2 12h5l3-9 4 18 3-9h5",
    gene: "M2 15C13 16 8 2 19 3M5 21C16 22 11 8 22 9M4 15l3 5M8 14l3 4M13 6l3 4M17 4l3 5",
    more: "M2 7h3m5 0h12M2 17h12m5 0h3M10 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0ZM19 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Z"
};

export function createRefiner(change) {
    const get=id=>document.getElementById(id);
    const bar=get("refine-fields"), chips=get("refine-tags"), roles=get("refine-roles"), papers=get("refine-papers");
    const menus=new Map();
    let current={}, context, pool=[], active=null, version=0;
    const selected=kind=>listOf(current[kind]);
    function nameOf(kind,id) {
        if (kind==="mp") return context.mpName(id);
        if (kind==="disease") return context.diseaseName(id);
        if (kind==="role") return (id==="impc"?"IMPC":"MGI")+" side";
        const facet=paperFields.find(([key])=>key===kind);
        if (facet) return facet[1]+" \u2265"+number(Number(id));
        return id;
    }
    function set(kind,values) {
        if (values.length) current[kind]=values;
        else delete current[kind];
        if (kind==="gene" && !values.length && !context.genes.size) delete current.role;
        change();
    }
    function close(focus=false) {
        if (!active) return;
        const menu=active;
        active=null;
        menu.panel.hidden=true;
        menu.trigger.setAttribute("aria-expanded","false");
        if (menu.input) menu.input.value="";
        if (focus) menu.trigger.focus({preventScroll:true});
    }
    function open(menu) {
        if (active===menu) return close(true);
        close();
        active=menu;
        menu.panel.hidden=false;
        menu.trigger.setAttribute("aria-expanded","true");
        if (menu.input) {
            menu.render();
            menu.input.focus({preventScroll:true});
        }
        const rect=menu.panel.getBoundingClientRect();
        if (rect.bottom>innerHeight-10 || rect.top<0) {
            menu.trigger.scrollIntoView({block:"start",inline:"nearest"});
        }
    }
    function makeMenu(kind,label) {
        const holder=node("div","","filter-control");
        const trigger=button("",()=>open(menu));
        const caption=node("span",label);
        const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
        svg.setAttribute("aria-hidden","true");
        svg.setAttribute("viewBox","0 0 24 24");
        const path=document.createElementNS(svg.namespaceURI,"path");
        path.setAttribute("d",filterIcons[kind]);
        svg.append(path);
        trigger.append(svg,caption);
        trigger.className="filter-button";
        trigger.id="open-"+kind;
        const panel=kind==="more"?get("refine-panel"):node("div","");
        panel.className="filter-popover";
        panel.hidden=true;
        if (!panel.id) panel.id="popover-"+kind;
        trigger.setAttribute("aria-controls",panel.id);
        trigger.setAttribute("aria-expanded","false");
        panel.setAttribute("role","group");
        panel.setAttribute("aria-label",kind==="more"?label:label+" filters");
        holder.append(trigger,panel);
        bar.append(holder);
        const menu={trigger,caption,panel,holder,kind,label};
        menus.set(kind,menu);
        return menu;
    }
    for (const [kind,label] of fields) {
        const menu=makeMenu(kind,label);
        const input=document.createElement("input");
        input.type="search";
        input.placeholder="Search "+({mp:"phenotypes",gene:"genes",disease:"diseases"})[kind];
        input.setAttribute("aria-label",input.placeholder);
        input.autocomplete="off";
        input.spellcheck=false;
        input.id="filter-"+kind;
        menu.input=input;
        const list=node("div","","filter-list");
        list.id=input.id+"-options";
        const clear=button("Clear "+label.toLowerCase(),()=>{set(kind,[]);input.focus();});
        clear.className="clear-facet";
        menu.panel.append(input);
        let mode="terms";
        if (kind==="mp") {
            const modes=node("div","","facet-modes");
            for (const [value,title] of [["terms","Phenotypes"],["groups","Categories"]]) {
                const b=button(title,()=>{
                    mode=value;
                    for (const el of modes.children) el.setAttribute("aria-pressed",String(el===b));
                    input.value="";
                    menu.render();
                });
                b.setAttribute("aria-pressed",String(value===mode));
                modes.append(b);
            }
            menu.panel.append(modes);
        }
        menu.panel.append(list,clear);
        let seen=-1, choices=[];
        menu.render=(keep=false)=>{
            const before=keep?list.scrollTop:0;
            const focused=list.contains(document.activeElement)?document.activeElement.value:null;
            if (seen!==version) {
                const other={...current};
                delete other[kind];
                if (kind==="gene") delete other.role;
                const source=kind==="disease" && context.beforeSide ? context.beforeSide : pool;
                choices=optionsFor(kind,restrictRows(source,other,context),context,current.role);
                seen=version;
            }
            const all=kind!=="mp"?choices:choices.filter(o=>o.key.startsWith("term:")===(mode==="terms"));
            const shown=searchOptions(all,input.value);
            const picked=new Set(selected(kind));
            clear.hidden=!picked.size;
            list.replaceChildren();
            if (!shown.length) list.append(node("p","No matching options"));
            let next=0;
            function appendRows() {
                const limit=Math.min(next+60,shown.length);
                const fragment=document.createDocumentFragment();
                while(next<limit) {
                    const item=shown[next++];
                    const row=node("label","");
                    const box=document.createElement("input");
                    box.type="checkbox";
                    box.value=item.key;
                    box.checked=picked.has(item.key);
                    box.setAttribute("aria-label",item.name);
                    box.onchange=()=>{
                        const values=selected(kind).filter(v=>v!==item.key);
                        if (box.checked) values.push(item.key);
                        set(kind,values);
                    };
                    const text=node("span",item.name.replaceAll("/", "/\u200b"));
                    if (item.detail) row.title=item.detail;
                    if (item.detail==="Disease group" || item.detail==="Subcategory") text.append(node("small",item.detail));
                    row.append(box,text,node("b",number(item.n)));
                    fragment.append(row);
                }
                list.append(fragment);
            }
            appendRows();
            while (next<shown.length && list.scrollHeight<before+list.clientHeight) appendRows();
            list.scrollTop=before;
            list.onscroll=()=>{ if (list.scrollTop+list.clientHeight>list.scrollHeight-60) appendRows(); };
            if (focused) [...list.querySelectorAll("input")].find(e=>e.value===focused)?.focus({preventScroll:true});
        };
        input.oninput=()=>menu.render();
        input.onkeydown=e=>{
            if (e.isComposing) return;
            const box=list.querySelector("input");
            if (e.key==="ArrowDown") { e.preventDefault(); box?.focus(); }
            if (e.key==="Enter" && box) {
                e.preventDefault();
                if (list.children.length===1 || normalize(box.getAttribute("aria-label"))===normalize(input.value)) box.click();
                else box.focus();
            }
        };
        list.onkeydown=e=>{
            if (e.key==="Enter") { e.preventDefault(); e.target.click(); }
            if (e.key==="ArrowUp" || e.key==="ArrowDown") {
                e.preventDefault();
                const row=e.target.parentElement;
                if (e.key==="ArrowUp") (row.previousElementSibling?.querySelector("input")||input).focus();
                else row.nextElementSibling?.querySelector("input")?.focus();
            }
        };
    }
    makeMenu("more","More filters");
    document.addEventListener("pointerdown",e=>{if (active && !active.holder.contains(e.target)) close();});
    document.addEventListener("keydown",e=>{
        if (active && e.key==="Escape") { e.preventDefault();close(true); }
    });
    document.addEventListener("focusin",e=>{if(active && !active.holder.contains(e.target)) close();});
    function update(cards,env,total=cards.length) {
        version++;
        context=env;
        pool=cards;
        const narrowed=restrictRows(cards,current,env);
        const n=narrowed.length;
        get("result-total").textContent=number(n)+(n===total?"":" of "+number(total))+(total===1?" card":" cards");
        chips.replaceChildren();
        function chip(name,remove) {
            const b=button(name+"  ×",remove);
            b.setAttribute("aria-label","Remove filter "+name);
            chips.append(b);
        }
        for (const [key] of fields) for (const value of selected(key)) {
            chip(nameOf(key,value)||value,()=>set(key,selected(key).filter(x=>x!==value)));
        }
        if (current.role) chip(nameOf("role",current.role),()=>set("role",[]));
        for (const [kind] of paperFields) {
            if (current[kind]) chip(nameOf(kind,current[kind]),()=>set(kind,[]));
        }
        for (const [label,remove] of env.extra) chip(label,remove);
        roles.replaceChildren();
        if (!env.single && (current.gene || env.genes.size)) {
            const names=selected("gene");
            const block=facetBlock(names.length===1 ? names[0]+" as" : "Selected genes as");
            for (const [value,label] of [["","Either"],["impc","IMPC"],["mgi","MGI"]]) {
                const count=restrictRows(pool,{...current,role:value},env).length;
                const row=facetOption(block.list,"refine-role",label,count,(current.role||"")===value,()=>{
                    if (value) current.role=value;
                    else delete current.role;
                    change();
                },!value);
                row.dataset.tab=value;
            }
            roles.append(block.section);
        }
        // One row of thresholds per side, left out when every card of the search shares that side's paper count:
        // the searched gene of a gene view would only ever hide all of its own cards or none of them.
        papers.replaceChildren();
        for (const [kind,label,side] of paperFields) {
            const spread=new Set(pool.map(c=>paperTotal(c,side,env)));
            if (spread.size<2 && !current[kind]) continue;
            const block=facetBlock(label);
            for (const step of ["",...paperSteps]) {
                const value=String(step);
                const count=restrictRows(pool,{...current,[kind]:value},env).length;
                facetOption(block.list,"refine-"+kind,step?"\u2265"+number(step):"All",count,
                    (current[kind]||"")===value,()=>{
                        if (step) current[kind]=value;
                        else delete current[kind];
                        change();
                    },!step);
            }
            papers.append(block.section);
        }
        for (const [kind,menu] of menus) {
            const count=kind==="more"?env.extra.length+Number(!!current.role)
                +paperFields.filter(([key])=>current[key]).length:selected(kind).length;
            menu.caption.textContent=menu.label+(count?" ("+count+")":"");
            menu.trigger.classList.toggle("applied",count>0);
        }
        get("reset-filters").hidden=!chips.children.length;
        get("filter-empty").hidden=n!==0 || !chips.children.length;
        active?.render?.(true);
        return new Set(narrowed.map(c=>c.card_id));
    }
    return {close,update,reset:()=>{current={};}, get state(){return current;},
        restore(params){close();current=readFilters(params);}};
}
