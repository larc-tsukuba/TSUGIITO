// Keep the landing page independent of per-card files and the paper index.
// Regenerate with node pipeline/build-search.mjs whenever the card manifest changes.
export async function searchCatalog(load, manifest) {
    const sets = await Promise.all(manifest.sets.map(async ({index, name}) => Promise.all([
        load(index), load(name.replace("cards", "hypothesis_levels") + ".json")
    ])));
    const findings = await Promise.all(["findings.json","findings_het.json","findings_any.json"].map(load));
    const genes = new Map(), terms = new Map(), levels = {}, names = {};
    function gene(symbol) {
        if (!genes.has(symbol)) genes.set(symbol, [0,0,0]);
        return genes.get(symbol);
    }
    for (const data of findings) for (const [symbol] of data.genes) gene(symbol);
    for (const [,meta] of sets.slice().reverse()) {
        Object.assign(levels, meta.levels);
        Object.assign(names, meta.names);
    }
    for (const [cards] of sets) for (const card of cards) {
        if (card.impc_recheck === "undecided") continue;
        const extra = card.known_rule === "any";
        gene(card.unknown_gene)[extra ? 2 : 0]++;
        gene(card.known_gene)[extra ? 2 : 1]++;
        if (extra) continue;
        const id = card.mp_term_id;
        for (const level of ["top","mid","term"]) for (const key of level === "term" ? [id] : levels[id]?.[level] || []) {
            const token = level + key;
            if (!terms.has(token)) terms.set(token, [key, level === "term" ? card.mp_term_name : names[key] || key, level, 0]);
            terms.get(token)[3]++;
        }
    }
    return {version:manifest.version, genes:[...genes], phenotypes:[...terms.values()]};
}
