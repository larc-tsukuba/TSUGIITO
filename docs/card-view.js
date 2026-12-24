// Controls shared by gene and phenotype cards. Each card owns its search and paging state.
function node(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
}

export function disclosure(title, cls, open = false) {
    const box = node("details", cls);
    const summary = node("summary");
    summary.append(title);
    box.append(summary);
    box.open = open;
    return box;
}

function searchBox(label, placeholder) {
    const input = node("input", "card-filter");
    input.type = "search";
    input.placeholder = placeholder;
    input.setAttribute("aria-label", label);
    return input;
}

function counter(summary, total) {
    const count = node("output", "item-count", total);
    summary.append(count);
    return count;
}

export function supportSection(section, total) {
    const title = section.querySelector("h4");
    const box = disclosure(title, "support-fold", true);
    counter(box.firstChild, total);
    box.append(section.querySelector(".link-body"));
    section.append(box);
}

// Sort annotation rows, not genotypes pooled across mouse models.
export function reportList(section, items, finding, writeDetails) {
    const total = items.length;
    const box = disclosure(section.querySelector("h4"), "report-fold", true);
    const count = counter(box.firstChild, total);
    box.append(...section.childNodes);
    section.append(box);
    const same = items.filter(item => item.term === finding).length;
    const mixed = same > 0 && same < total;
    if (total && !same) box.append(node("p", "report-hint", "More specific than the IMPC phenotype"));

    const list = node("div", "report-items");
    const rows = items.map(item => {
        const pmids = [...new Set(item.pmids.map(String))];
        const title = node("span");
        const model = mixed && item.term !== finding ? "More specific" : "";
        const papers = pmids.length === 1 ? "PMID " + pmids[0] : pmids.length + " PMIDs";
        title.append(node("span", "known-term", item.term),
            node("span", "report-meta", [model, item.kind, papers].filter(Boolean).join(" · ")));
        const row = disclosure(title, "report-entry", total === 1);
        const show = () => {
            const body = node("div", "report-body");
            writeDetails(body, {...item, pmids});
            row.append(body);
        };
        if (row.open) show();
        else row.addEventListener("toggle", () => {
            if (row.open && row.childElementCount === 1) show();
        });
        // Keep the selected title visible after both expansion and collapse.
        row.firstChild.addEventListener("click", () => requestAnimationFrame(() => {
            if (row.isConnected && list.scrollHeight > list.clientHeight) {
                list.scrollTop += row.getBoundingClientRect().top - list.getBoundingClientRect().top;
            }
        }));
        const key = [item.term, ...pmids.map(id => "PMID " + id)].join(" ").toLowerCase();
        return {row, key, papers: pmids.length};
    }).sort((a, b) => b.papers - a.papers);
    list.append(...rows.map(x => x.row));
    if (total >= 10) {
        const input = searchBox("Filter published phenotypes", "Filter by phenotype or PMID");
        const empty = node("p", "no-match", "No matching entries.");
        empty.hidden = true;
        input.addEventListener("input", () => {
            const q = input.value.trim().toLowerCase();
            let n = 0;
            for (const {row, key} of rows) {
                row.hidden = !key.includes(q);
                if (!row.hidden) n++;
            }
            count.textContent = q ? n + " / " + total : total;
            empty.hidden = Boolean(n);
            list.scrollTop = 0;
        });
        box.append(input, empty);
    }
    box.append(list);
}

export function crePages(host, table, lines, stocks, makeRow) {
    const size = 5;
    const body = table.tBodies[0];
    if (lines.length <= size) {
        lines.forEach(line => body.append(makeRow(line)));
        host.append(table);
        return;
    }
    const index = lines.map(line => ({
        line,
        key: [line.cre.replace(/[<>]/g, ""), line.driver, ...line.detected,
            ...stocks(line).flatMap(([repo, id]) => [repo, id, repo + ":" + id])]
            .join(" ").toLowerCase()
    }));
    let start = 0;
    const input = searchBox("Filter Cre lines", "Allele, driver, stock or expressed tissue");
    const bar = node("div", "cre-bar");
    const empty = node("p", "no-match", "No matching Cre lines.");
    const pager = () => {
        const group = node("div", "cre-pages");
        const previous = node("button", "", "‹");
        const next = node("button", "", "›");
        const status = node("output");
        previous.type = next.type = "button";
        previous.setAttribute("aria-label", "Previous Cre lines");
        next.setAttribute("aria-label", "Next Cre lines");
        group.append(previous, status, next);
        const move = delta => {
            start += delta;
            draw();
            if (group === bottom.group) {
                const article = host.closest("article");
                article.scrollTop += bar.getBoundingClientRect().top
                    - article.querySelector(".card-controls").getBoundingClientRect().bottom - 6;
                (top.next.disabled ? top.previous : top.next).focus({preventScroll: true});
            }
        };
        previous.onclick = () => move(-size);
        next.onclick = () => move(size);
        return {group, previous, next, status};
    };
    const top = pager(), bottom = pager();
    bar.append(input, top.group);
    host.append(bar, table, empty, bottom.group);
    let displayed = [];
    function draw() {
        const words = input.value.trim().toLowerCase().split(/\s+/);
        const matches = index.filter(item => words.every(w => item.key.includes(w)));
        const page = matches.slice(start, start + size);
        if (displayed.length !== page.length || page.some((item, i) => item !== displayed[i])) {
            const keep = new Map(displayed.map((item, i) => [item, body.rows[i]]));
            body.replaceChildren(...page.map(item => keep.get(item) || makeRow(item.line)));
            displayed = page;
        }
        const n = matches.length;
        for (const {previous, next, status} of [top, bottom]) {
            previous.disabled = start === 0;
            next.disabled = start + size >= n;
            status.textContent = n ? (start + 1) + "–" + Math.min(start + size, n) + " of " + n : "0";
        }
        bottom.group.hidden = n <= size;
        table.hidden = !n;
        empty.hidden = Boolean(n);
    }
    input.oninput = () => { start = 0; draw(); };
    draw();
}

export function cardNav(article, signal) {
    const header = article.querySelector(".card-controls");
    const nav = node("div", "card-nav");
    header.append(nav);
    const tabs = [];
    let target = null;
    function activate(tab) {
        for (const a of tabs) {
            if (a === tab) a.button.setAttribute("aria-current", "location");
            else a.button.removeAttribute("aria-current");
        }
    }
    function offset(el) {
        return el.getBoundingClientRect().top - header.getBoundingClientRect().bottom;
    }
    article.addEventListener("scroll", () => {
        if (target !== null && Math.abs(article.scrollTop - target) < 2) return;
        target = null;
        const atEnd = article.scrollTop > 0 && article.scrollTop + article.clientHeight >= article.scrollHeight - 1;
        const current = atEnd ? tabs.at(-1) : tabs.filter(t => offset(t.el) <= 3).at(-1);
        activate(current || tabs[0]);
    }, {signal});
    return (label, el) => {
        const button = node("button", "", label);
        button.type = "button";
        const tab = {el, button};
        button.onclick = () => {
            if (el.tagName === "DETAILS") el.open = true;
            article.scrollTop = tab === tabs[0] ? 0 : article.scrollTop + offset(el);
            target = article.scrollTop;
            activate(tab);
        };
        nav.append(button);
        tabs.push(tab);
        if (tabs.length === 1) activate(tab);
    };
}

// IMSR groups both floxed and knockout-first alleles under "conditional".
// Check both names: the MGI symbol can differ from the repository's strain name.
export function floxStatus(row) {
    const names = (row[6] || "") + " " + (row[4] || "");
    if (/<tm\d+a(?:\(|[A-Z])/.test(names)) return "knockout-first";
    if (/<tm\d+c\(/.test(names) || /flox/i.test(names)) return "floxed";
    return "unconfirmed";
}

// Preserve the table's evidence ordering within each class, including folded stocks.
export function floxExample(rows) {
    const available = rows.filter(row => row[6] && row[3].some(state =>
        ["live", "sperm", "embryo", "ovaries"].includes(state)));
    return available.find(row => floxStatus(row) === "floxed")
        ?? available.find(row => floxStatus(row) === "unconfirmed")
        ?? available[0];
}

// Select the leading knockout comparison after both genes' stock lists have loaded.
// Keep the release's measurement and zygosity. Do not mutate cached card details.
export function prioritizedCrosses(card, conditionalRows) {
    const designs = card.designs || [];
    const {unknown_mgi: a, known_mgi: b} = card;
    if (!designs.length || !a || !b || a === b) return designs;
    const mice = design => (design.parts || []).filter(p => typeof p === "object");
    const knockout = design => {
        const parts = mice(design);
        return parts.length === 2 && parts.every(p => / (?:[+−-]\/[−-]|fl\/fl)$/.test(p.label))
            && [a, b].every(id => parts.some(p => p.mgi === id));
    };
    const pairs = designs.filter(knockout);
    const whole = pairs.find(d => !mice(d).some(p => p.label.endsWith(" fl/fl")));
    const tissue = pairs.find(d => d !== whole);
    if (!whole && !tissue) return designs;
    const other = designs.filter(d => !pairs.includes(d));
    const rows = [a, b].map(id => {
        const row = floxExample(conditionalRows(id));
        return row && floxStatus(row) === "floxed" ? row : null;
    });
    // If the only original option requires conversion, retain its explicit warning.
    if (!rows.some(Boolean) || (!whole && !rows[1])) {
        return [...[whole, tissue].filter(Boolean), ...other];
    }

    const base = whole || tissue;
    const original = mice(base);
    const [left, right] = [a, b].map((id, i) => {
        const part = original.find(p => p.mgi === id);
        if (!rows[i]) return part;
        const gene = i === 0 ? card.unknown_gene : card.known_gene;
        const suffix = part.label.includes("+/") ? "fl/+" : "fl/fl";
        return {mgi:id, label:gene + " " + suffix, strains:[rows[i]]};
    });
    // Both release templates put the IMPC readout last, after the two genotype parts.
    const tail = base.parts.at(-1);
    if (typeof tail !== "string") return designs;
    const readout = whole
        ? tail.replace(/^ and /, ", then ").replace("in each littermate genotype: wild type,", "across four groups: controls,")
        : tail;
    const [first, second] = rows[0] && !rows[1] ? [right, left] : [left, right];
    const preferred = {
        parts:["Cross ", first, " with ", second, " and a tissue Cre line" + readout],
        outcomes:base.outcomes
    };
    return [preferred, ...(whole ? [whole] : []), ...other];
}
