// One rank per visible IMPC gene–phenotype pair. Each profile stores similarity
// at index 0. Missing profiles follow measured values in either direction.
export function phenotypeGroups(cards, topics, mpOrder = new Map()) {
    const similarity = (gene, term, missing) => {
        const value = topics?.genes?.[gene]?.[1]?.[term]?.[0];
        return Number.isFinite(value) ? value : missing;
    };
    const groups = new Map();
    for (const card of cards) {
        const mpId = card.mp_term_id;
        const key = `${card.unknown_mgi}|${mpId}`;
        if (!groups.has(key)) groups.set(key, {
            key, mpId, name: card.mp_term_name, cards: [],
            impc: similarity(card.unknown_mgi, mpId, Infinity),
        });
        groups.get(key).cards.push(card);
    }
    const all = [...groups.values()];
    for (const group of all) {
        const mgi = card => similarity(card.known_mgi, group.mpId, -Infinity);
        group.cards.sort((a, b) => mgi(b) - mgi(a)
            || a.known_gene.localeCompare(b.known_gene) || a.card_id.localeCompare(b.card_id));
        group.bestMGI = mgi(group.cards[0]);
    }
    const place = group => mpOrder.get(group.mpId) ?? Infinity;
    return all.sort((a, b) => a.impc - b.impc || b.bestMGI - a.bestMGI
        || place(a) - place(b) || a.name.localeCompare(b.name)
        || a.cards[0].unknown_gene.localeCompare(b.cards[0].unknown_gene) || a.key.localeCompare(b.key));
}

export function matchLevel(index, mp, disease) {
    const pair = index?.matches[mp]?.[disease];
    return pair?.[0].length ? 2 : pair?.[1].length ? 1 : 0;
}

export function curatedMatch(index, mp, id) {
    return index?.matches[mp]?.[id]?.[0].some(h => index.flags?.[id]?.[h] & 3) ?? false;
}

// A paired phenotype tile adds a disease filter, but keeps the phenotype search order.
// Explicit disease queries (including combined searches) still prioritize direct matches.
export function matchOrder(choice, {diseaseQuery, phenotypeOnly, diseaseFilter}) {
    if (["first", "direct", "off"].includes(choice)) return choice;
    return diseaseQuery || (diseaseFilter && !phenotypeOnly) ? "direct" : "off";
}

// Only the IMPC gene's own disease associations can change the order.
// Preserve the caller's ordering within each tier, including missing data.
export function prioritize(groups, index, itemsFor, accepts, mode = "first") {
    const buckets = [[], [], []];
    const direct = new Set(), matched = new Set();
    for (const group of groups) {
        const gene = group.cards[0].unknown_gene;
        const mp = group.mpId;
        const key = gene + "|" + mp;
        let best = 0;
        if (index.matches[mp]) {
            for (const {id} of itemsFor(gene) || []) {
                const pair = index.matches[mp][id];
                if (!pair || !accepts(id)) continue;
                matched.add(key);
                if (curatedMatch(index, mp, id)) {
                    direct.add(key);
                    best = 2;
                    break;
                }
                if (mode === "first") best = Math.max(best, matchLevel(index, mp, id));
            }
        }
        buckets[best].push(group);
    }
    return {count: matched.size, direct: direct.size,
        rows: mode === "off" ? groups : buckets[2].concat(buckets[1], buckets[0])};
}

export function diseasePage(index, item) {
    const id = index?.diseasePages?.[item.id] ?? item.id;
    if (id.startsWith("MONDO:")) return "https://monarchinitiative.org/" + id + "#disease-to-phenotype";
    if (index?.diseasePages?.[item.id] === item.id && id.startsWith("ORPHA:")) {
        return "https://hpo.jax.org/browse/disease/" + id;
    }
    return item.url;
}

// Display matches in place. Only disease resources and supporting papers are links.
export function phenotypeSummary(doc, index, id, mp, gene, profile) {
    const box = doc.createElement("div");
    box.className = "hp-summary";
    function node(tag, text, cls) {
        const el = doc.createElement(tag);
        el.textContent = text;
        if (cls) el.className = cls;
        return el;
    }
    function appendPapers(parent, row) {
        for (const paper of row?.papers || []) {
            const line = node("span", "");
            line.className = "hp-papers";
            const qualifier = paper.term === row.mp ? "" : " · More specific phenotype · " + paper.name;
            line.append("MGI" + (paper.model ? " · " + paper.model : "") + qualifier + " · ");
            paper.pmids.forEach((pmid, i) => {
                const link = node("a", "PMID " + pmid);
                link.href = "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/";
                link.target = "_blank";
                link.rel = "noopener";
                if (i) line.append(", ");
                line.append(link);
            });
            parent.append(line);
        }
    }
    const flags = index.flags[id] || {};
    function feature(parent, h) {
        const name = node("span", index.names[h], "hp-name");
        name.title = h + " · " + ["HPOA", "Orphadata", "DisMech"].filter((_, i) => flags[h] & (1 << i)).join(" · ");
        parent.append(name);
        if (flags[h] & 8) parent.append(node("small", "Human diagnostic criterion or sign · Orphadata"));
        if (!(flags[h] & 3)) parent.append(node("small", "DisMech only · AI-assisted"));
    }
    const [exact, near] = index.matches[mp]?.[id] || [[], []];
    const priority = h => (flags[h] & 8) ? 2 : (flags[h] & 3) ? 1 : 0;
    for (const [label, ids, cls] of [["Matching", exact, "hp-exact"], ["Related", near, "hp-related"]]) {
        if (!ids.length) continue;
        const group = node("div", "", cls);
        group.append(node("span", label + (ids.length === 1 ? " phenotype" : " phenotypes"), "hp-kind"));
        for (const h of [...ids].sort((a,b) => priority(b) - priority(a) ||
            index.names[a].localeCompare(index.names[b], "en"))) {
            feature(group, h);
            if (ids === near) {
                const kind = index.paths[mp][h][0];
                group.append(node("small", kind === "broader" ? "Broader human term" :
                    kind === "narrower" ? "More specific human term" : "Broader or narrower mapping"));
            }
        }
        if (ids === exact) appendPapers(group, profile.find(row => row.mp === mp));
        box.append(group);
    }
    const others = profile.filter(row => row.mp !== mp);
    if (others.length) {
        const group = node("div", "", "hp-profile");
        group.append(node("span", (others.length === 1 ? "Other IMPC phenotype in " :
            "Other IMPC phenotypes in ") + gene, "hp-kind"));
        for (const row of others) {
            group.append(node("strong", row.name));
            appendPapers(group, row);
            for (const condition of row.conditions) group.append(node("small", condition));
            for (const h of Object.keys(row.hits)) feature(group, h);
        }
        box.append(group);
    }
    return box;
}
