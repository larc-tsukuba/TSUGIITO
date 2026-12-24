// Associations are independent of card creation, eligibility and rank.
export const normalize = text => text.toLowerCase().replace(/[\s\u2010-\u2015\u2212-]+/gu, "");

// Select the evidence for this mouse ortholog only. Several variants may cite one GWAS study.
export function clinicalLinks(rows) {
    const result = [];
    for (const source of ["ClinGen", "GWAS"]) {
        const seen = new Set();
        const records = rows.filter(row => {
            if (row.source !== source || !row.url || seen.has(row.url)) return false;
            seen.add(row.url);
            return true;
        });
        const used = new Set();
        for (const row of records) {
            const study = source === "GWAS";
            const detail = study ? row.study : row.type;
            let label = records.length === 1 ? source : source + " (" + detail + ")";
            if (used.has(label)) label += " · " + row.date;
            used.add(label);
            const title = [row.human, detail, row.assessment, row.date].filter(Boolean).join(" · ");
            result.push([label, row.url, title]);
        }
    }
    return result;
}

export function indexDiseases(data) {
    const mice = new Map();
    const byMouse = new Map();
    for (const [mouse, orthologs] of Object.entries(data.genes)) {
        for (const {id, symbol} of orthologs) {
            if (!mice.has(id)) mice.set(id, []);
            mice.get(id).push({mouse, human: symbol});
        }
    }
    const entries = new Map();
    for (const [id, item] of Object.entries(data.diseases)) {
        const entry = {...item, id, keys: [id, item.name, ...item.aliases].map(normalize), matches: new Map()};
        entries.set(id, entry);
        for (const link of item.links) {
            for (const {mouse, human} of mice.get(link.id) || []) {
                if (!entry.matches.has(mouse)) {
                    entry.matches.set(mouse, []);
                    if (!byMouse.has(mouse)) byMouse.set(mouse, []);
                    byMouse.get(mouse).push(entry);
                }
                entry.matches.get(mouse).push({...link, human});
            }
        }
    }
    for (const [mouse, items] of byMouse) {
        const priority = entry => Math.min(...entry.matches.get(mouse).map(link => link.priority));
        items.sort((a,b) => priority(a) - priority(b) || a.name.localeCompare(b.name, "en") || a.id.localeCompare(b.id));
    }
    return {entries, byMouse, genes: data.genes, version: data.version, source: data.source};
}

export function suggest(entries, text) {
    const q = normalize(text);
    if (!q) return [];
    const hits = [];
    for (const entry of entries.values()) {
        let rank = 3, alias = "";
        entry.keys.forEach((key, i) => {
            const r = key === q ? 0 : key.startsWith(q) ? 1 : key.includes(q) ? 2 : 3;
            if (r < rank) {
                rank = r;
                alias = i >= 2 ? entry.aliases[i-2] : "";
            }
        });
        if (rank < 3) hits.push({entry, rank, alias});
    }
    return hits.sort((a,b) => a.rank - b.rank || a.entry.name.localeCompare(b.entry.name, "en")
        || a.entry.id.localeCompare(b.entry.id));
}

// Traverse the already ordered cards. Never recompute ranks on just the matched partners.
export function matchingCards(entry, cards) {
    const found = new Map();
    for (const card of cards) {
        const impc = entry.matches.has(card.unknown_gene);
        const mgi = entry.matches.has(card.known_gene);
        if (impc || mgi) found.set(card.card_id, {card, side: impc && mgi ? "Both" : impc ? "IMPC only" : "MGI only"});
    }
    return [...found.values()];
}

// A hidden card is not evidence of a missing partner. Count distinct gene + MP pairs.
export function unmatchedFindings(findings, cards) {
    const pairs = new Set(cards.map(c => c.unknown_mgi + "|" + c.mp_term_id));
    const rows = new Map();
    for (const [g, t, , , , , undecided] of findings.rows) {
        if (undecided) continue;
        const [gene, mgi] = findings.genes[g];
        const [id, name] = findings.terms[t];
        const key = mgi + "|" + id;
        if (!pairs.has(key)) rows.set(key, {gene, mgi, id, name});
    }
    return [...rows.values()];
}

// Preserve the original ORPHA links. Only a reviewed, unique exact cross-reference
// can put two sources on the same disease. A classification never transfers a gene.
const searchTerms = {
    "MONDO:0005147": ["type 1 diabetes", "diabetes mellitus type 1", "T1D"],
    "MONDO:0005148": ["type 2 diabetes", "diabetes mellitus type 2", "T2D"],
    "MONDO:0005044": ["hypertension"]
};

export function extendDiseases(base, extension) {
    if (extension.baseVersion !== base.version) throw new Error("Incompatible clinical index");
    const diseases = {...base.diseases};
    for (const [key, item] of Object.entries(extension.diseases)) {
        const old = diseases[key];
        if (key.startsWith("ORPHA:") && !old) throw new Error("Unknown Orphanet mapping " + key);
        const aliases = new Set([...(old?.aliases ?? []), item.name, ...item.aliases,
            item.mondo, ...(searchTerms[item.mondo] || [])]);
        const name = old?.name ?? item.name;
        aliases.delete(name);
        aliases.delete(key);
        diseases[key] = {...item, name, aliases:[...aliases], url:old?.url ?? item.url,
            links:[...(old?.links || []), ...item.links]};
    }
    return {...base, diseases};
}

export function extendClasses(orpha, extension) {
    if (orpha.version !== extension.baseVersion) throw new Error("Incompatible clinical hierarchy");
    const tree = extension.tree;
    const nodes = {...orpha.nodes, ...tree.nodes};
    const union = keys => [...new Set(keys.flatMap(key => nodes[key].ids))];
    // Specialty paths are retained under their own root. These browsing
    // shortcuts are set unions, not new ID equivalences or clinical subtypes.
    const categories = [...tree.categories, "TSUGIITO:orphanet"];
    nodes["TSUGIITO:orphanet"] = {name:"Rare diseases (Orphanet)", ids:union(orpha.categories),
        children:orpha.categories};
    const diabetes = ["MONDO:0005015", "ORPHA:101952"];
    if (diabetes.every(id => nodes[id])) {
        nodes["TSUGIITO:diabetes"] = {name:"Diabetes mellitus", aliases:["diabetes", "DM"],
            ids:union(diabetes), children:diabetes};
        nodes[diabetes[0]] = {...nodes[diabetes[0]], name:"Diabetes mellitus (Mondo)", aliases:[]};
        const metabolic = "MONDO:0005066";
        const slot = categories.indexOf(metabolic);
        if (slot >= 0) {
            const children = ["TSUGIITO:diabetes", metabolic];
            nodes["TSUGIITO:metabolic"] = {name:"Metabolic diseases",
                aliases:["metabolism"], ids:union(children), children};
            nodes[metabolic] = {...nodes[metabolic], name:"Metabolic disease (Mondo)",
                aliases:[...(nodes[metabolic].aliases || []), nodes[metabolic].name]};
            categories[slot] = "TSUGIITO:metabolic";
        } else categories.push("TSUGIITO:diabetes");
    }
    const urinary = "MONDO:0002118";
    if (nodes[urinary]) {
        nodes[urinary] = {...nodes[urinary], name:"Kidney and urinary tract diseases",
            aliases:[...(nodes[urinary].aliases || []), nodes[urinary].name, "renal", "kidney and urinary"]};
    }
    return {categories, nodes};
}

// The same disease may occur in several specialties. Membership is by ORPHA ID,
// never inferred from a word in a disease name or from a mouse phenotype.
export function indexClasses(tree, human) {
    const groups = new Map();
    for (const [key, node] of Object.entries(tree.nodes)) {
        const id = "group:" + key;
        const orpha = node.orpha || key.split("@")[0];
        const ids = new Set(node.ids.filter(member => human.entries.has(member)));
        if (!ids.size) continue;
        const aliases = [...(node.aliases || [])];
        if (!tree.nodes["TSUGIITO:orphanet"] && node.name.startsWith("Rare ")) aliases.push(node.name.slice(5));
        // Offer the rare subgroup for common word orders, always under its full label.
        const diabetes = /^Rare diabetes mellitus type ([12])$/i.exec(node.name);
        if (diabetes && !tree.nodes["TSUGIITO:orphanet"]) aliases.push("Type " + diabetes[1] + " diabetes mellitus", "Diabetes type " + diabetes[1]);
        groups.set(id, {id, name:node.name, orpha, aliases, ids,
            keys:[orpha, node.name, ...aliases].map(normalize),
            children:node.children.map(child => "group:" + child)});
    }
    const categories = tree.categories.map(key => "group:" + key).filter(id => groups.has(id));
    const paths = new Map();
    const queue = categories.map(id => [id]);
    for (const path of queue) {
        const id = path.at(-1);
        if (paths.has(id)) continue;
        paths.set(id, path);
        for (const child of groups.get(id).children) {
            if (groups.has(child)) queue.push([...path, child]);
        }
    }
    return {groups, categories, paths};
}

export function groupMatches(group, entries) {
    const matches = new Map();
    for (const id of group.ids) {
        const item = entries.get(id);
        for (const mouse of item.matches.keys()) {
            if (!matches.has(mouse)) matches.set(mouse, []);
            matches.get(mouse).push(item);
        }
    }
    return {...group, matches};
}

export function diseaseCounts(cards, human, side = "All") {
    // A narrower disease can change a card's side. Merge both genes across
    // all members of the candidate group before testing the selected side.
    const mask = {"IMPC only":1, "MGI only":2, Both:3}[side];
    const byMouse = new Map();
    for (const c of cards) {
        for (const symbol of [c.unknown_gene, c.known_gene]) {
            if (!byMouse.has(symbol)) byMouse.set(symbol, []);
            byMouse.get(symbol).push(c);
        }
    }
    const counts = new Map();
    return entry => {
        if (!counts.has(entry.id)) {
            const found = new Map();
            for (const id of entry.ids || [entry.id]) {
                for (const symbol of human.entries.get(id).matches.keys()) {
                    for (const c of byMouse.get(symbol) || []) {
                        const bits = (symbol === c.unknown_gene ? 1 : 0) | (symbol === c.known_gene ? 2 : 0);
                        found.set(c.card_id, (found.get(c.card_id) || 0) | bits);
                    }
                }
            }
            let n = found.size;
            if (mask) {
                n = 0;
                for (const bits of found.values()) if (bits === mask) n++;
            }
            counts.set(entry.id, n);
        }
        return counts.get(entry.id);
    };
}

// Build once for each ordered, visible card list. Positions are the original
// search order. The gene index encodes the IMPC/MGI side in the low bit.
// Expressions only reference selected terms. IDs keep links stable if labels change.
export function parseExpression(tokens, keys) {
    if (!Array.isArray(tokens) || tokens.length>4096) throw Error("The expression is too long.");
    const used=new Set();
    let i=0;
    function atom(depth) {
        if (depth>40) throw Error("Too many nested groups.");
        const key=tokens[i++];
        if (key==="(") {
            const inner=group(depth+1);
            if (tokens[i++]!==")") throw Error("Add the missing closing parenthesis.");
            return inner;
        }
        if (!keys.has(key)) throw Error("Expected a selected term or an opening parenthesis.");
        used.add(key);
        return key;
    }
    function group(depth) {
        const factors=[atom(depth)];
        while (tokens[i]==="AND" || tokens[i]==="OR") {
            const op=tokens[i++], next=atom(depth);
            if (op==="AND") factors.push([op,factors.pop(),next]);
            else factors.push(next);
        }
        return factors.reduce((left,right)=>["OR",left,right]);
    }
    const tree=group(0);
    if (i!==tokens.length) throw Error("Check the parentheses and add AND or OR between terms.");
    if (used.size!==keys.size) throw Error("Include each selected term. Use × to remove a term first.");
    return tree;
}

export function tokenizeExpression(text, names) {
    const labels=[...names].sort((a,b)=>b[1].length-a[1].length);
    const tokens=[];
    let at=0;
    while (at<text.length) {
        if (/\s/.test(text[at])) { at++; continue; }
        const rest=text.slice(at);
        const term=labels.find(([,name])=>name && rest.slice(0,name.length).toLowerCase()===name.toLowerCase()
            && (!rest[name.length] || /[\s()]/.test(rest[name.length])));
        if (term) {
            tokens.push(term[0]);
            at+=term[1].length;
            continue;
        }
        const op=rest.match(/^(?:AND\b|OR\b|[()])/i);
        if (!op) throw Error("Unrecognized term near “"+rest.slice(0,25)+"”. Use Add for new terms.");
        tokens.push(op[0].toUpperCase());
        at+=op[0].length;
    }
    parseExpression(tokens,new Set(names.keys()));
    return tokens;
}

// Retain the grouping of the remaining terms when a chip is removed.
export function expressionTerms(tree, active, root=true) {
    if (typeof tree==="string") return active.has(tree) ? [tree] : [];
    const [op,a,b]=tree;
    const l=expressionTerms(a,active,false), r=expressionTerms(b,active,false);
    if (!l.length || !r.length) return [...l,...r];
    return root ? [...l,op,...r] : ["(",...l,op,...r,")"];
}

export function indexSearch(cards) {
    const genes = new Map(), terms = new Map(), unique = [], seen = new Set();
    function add(map, key, position) {
        if (!map.has(key)) map.set(key, []);
        map.get(key).push(position);
    }
    for (const c of cards) {
        if (seen.has(c.card_id)) continue;
        seen.add(c.card_id);
        const i = unique.length;
        unique.push(c);
        add(genes, c.unknown_gene.toLowerCase(), 2*i);
        add(genes, c.known_gene.toLowerCase(), 2*i+1);
        add(terms, c.mp_term_id, i);
    }
    // A choice is one selected item, e.g. one category covering several terms.
    // Required choices always intersect. Only the other choices use the joins.
    return (fields, op = "AND", tree = null) => {
        const n = unique.length;
        const side = new Uint8Array(n), required = new Uint8Array(n).fill(1);
        const combined = new Uint8Array(n).fill(op === "AND" ? 1 : 0);
        const hit = new Uint8Array(n), group = new Uint8Array(n);
        let hasGroups = false;
        // A custom expression reuses the same indexes and preserves the original card order.
        if (tree) {
            const termsByKey=new Map(fields.flatMap(({kind,choices})=>
                choices.map(c=>[c.key,{kind,keys:[...c.keys]}])));
            function evaluate(node) {
                if (Array.isArray(node)) {
                    const [op,a,b]=node, left=evaluate(a), right=evaluate(b);
                    for (let i=0;i<n;i++) left[i]=op==="AND" ? left[i]&right[i] : left[i]|right[i];
                    return left;
                }
                const mask=new Uint8Array(n), term=termsByKey.get(node);
                if (!term) return mask.fill(1); // a field omitted for browse counts
                for (const key of term.keys) {
                    if (term.kind==="phenotype") {
                        for (const i of terms.get(key) || []) mask[i]=1;
                    } else for (const p of genes.get(key.toLowerCase()) || []) {
                        mask[p>>1]=1;
                        if (term.kind==="disease") side[p>>1]|=1<<(p&1);
                    }
                }
                return mask;
            }
            combined.set(evaluate(tree));
            hasGroups=true;
        }
        for (const {kind, choices, all} of tree ? [] : fields) {
            let flexible = false;
            group.fill(all ? 1 : 0);
            for (const choice of choices) {
                const separate = choice.required || all;
                const dest = separate ? hit.fill(0) : group;
                for (const key of choice.keys) {
                    if (kind === "phenotype") {
                        for (const i of terms.get(key) || []) dest[i] = 1;
                    } else {
                        for (const p of genes.get(key.toLowerCase()) || []) {
                            const i = p >> 1;
                            dest[i] = 1;
                            if (kind === "disease") side[i] |= 1 << (p & 1);
                        }
                    }
                }
                if (!choice.required) flexible = true;
                if (separate) {
                    const mask = choice.required ? required : group;
                    for (let i = 0; i < n; i++) mask[i] &= hit[i];
                }
            }
            if (!flexible) continue;
            hasGroups = true;
            if (op === "AND") for (let i = 0; i < n; i++) combined[i] &= group[i];
            else for (let i = 0; i < n; i++) combined[i] |= group[i];
        }
        const sides = [undefined, "IMPC only", "MGI only", "Both"];
        const result = [];
        for (let i = 0; i < n; i++) {
            if (required[i] && (!hasGroups || combined[i])) result.push({card:unique[i], side:sides[side[i]]});
        }
        return result;
    };
}

export function queryCards(cards, {gene = "", genes = null, terms = null, disease = null, op = "AND"}) {
    const fields = [];
    if (genes?.size || gene) fields.push({kind:"gene", choices:[{keys:genes?.keys() ?? [gene]}]});
    if (terms) fields.push({kind:"phenotype", choices:[{keys:terms}]});
    if (disease) fields.push({kind:"disease", choices:[{keys:disease.matches.keys()}]});
    return indexSearch(cards)(fields, op);
}
