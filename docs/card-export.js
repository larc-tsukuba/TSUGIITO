// Capture the full ordered result at the click, independent of page size and
// any subsequent changes to the filters. Shared gene data is cloned only once.
export function snapshot(groups, topics, diseases, model, isAny) {
    const sides = new Map(), associations = new Map();
    function side(c, role) {
        const gene = c[role + "_gene"], id = c[role + "_mgi"], mp = c.mp_term_id;
        const key = role + "|" + id + "|" + mp;
        if (!sides.has(key)) {
            const [total, terms] = topics.genes[id] ?? [];
            const entry = terms?.[mp];
            const diseaseKey = role === "unknown" ? key : gene;
            if (!associations.has(diseaseKey)) {
                associations.set(diseaseKey, diseases(gene, role === "unknown" ? mp : null));
            }
            sides.set(key, {
                gene, id, total: entry ? total : null, across: entry?.[2] ?? null,
                topics: entry ? topics.terms[mp].map((ui,i) => [topics.topics[ui], entry[1][i]]) : [],
                diseases: associations.get(diseaseKey)
            });
        }
        return sides.get(key);
    }
    return groups.flatMap((group, i) => group.cards.map(c => ({
        rank: i + 1, id: c.card_id, mp: c.mp_term_id, phenotype: c.mp_term_name,
        impc: side(c, "unknown"), mgi: side(c, "known"), model: model(c), untested: isAny(c)
    })));
}

export function exportControls(total, release, capture) {
    const box = document.createElement("div");
    box.className = "card-export";
    box.setAttribute("role", "group");
    const count = total.toLocaleString("en-US") + (total === 1 ? " card" : " cards");
    box.setAttribute("aria-label", "Export " + count + " across all pages");
    const status = document.createElement("span");
    status.setAttribute("role", "status");
    const label = (total === 1 ? "Export " : "Export all ") + count;
    status.textContent = label;
    box.append(status);
    const buttons = [];
    function busy(state, text) {
        status.textContent = text;
        for (const button of buttons) button.disabled = state;
    }
    function download(format) {
        let worker;
        const fail = reason => {
            worker?.terminate();
            console.error("Card export failed", reason);
            busy(false, "Export failed. Reload and retry.");
        };
        busy(true, "Preparing " + count + "…");
        try {
            worker = new Worker(new URL("./card-export-worker.js?v=1", import.meta.url), {type:"module"});
            worker.onerror = fail;
            worker.onmessage = ({data}) => {
                if (!data.file) return fail(data.error);
                worker.terminate();
                const link = document.createElement("a");
                link.href = URL.createObjectURL(data.file);
                link.download = "TSUGIITO_" + release + "_" + total + (total === 1 ? "_card." : "_cards.") + format;
                document.body.append(link);
                link.click();
                link.remove();
                setTimeout(() => URL.revokeObjectURL(link.href), 60000);
                busy(false, label);
            };
            worker.postMessage({format, release, cards:capture(), query:location.href, base:location.href.split("#")[0]});
        } catch (error) {
            fail(error);
        }
    }
    for (const [format, name] of [["xlsx", "Excel"], ["tsv", "TSV"]]) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = name;
        button.title = "Download " + count + " across all pages (." + format + ")";
        button.onclick = () => download(format);
        buttons.push(button);
        box.append(button);
    }
    return box;
}
