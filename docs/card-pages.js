export const sizes = [10, 20, 30, 50, 100];
export const defaultSize = 10;

// Count cards, not headings. A pair spanning pages retains its rank and labels.
export function cardPage(groups, requested, size) {
    const total = groups.reduce((sum, group) => sum + group.cards.length, 0);
    const pages = Math.max(1, Math.ceil(total / size));
    const page = Math.min(pages, Math.max(1, requested));
    const start = (page - 1) * size;
    const end = Math.min(total, start + size);
    const rows = [];
    let offset = 0;
    for (const [i, group] of groups.entries()) {
        if (offset >= end) break;
        const next = offset + group.cards.length;
        if (next > start) rows.push({...group, rank: i + 1,
            cards: group.cards.slice(Math.max(0, start - offset), end - offset)});
        offset = next;
    }
    return {total, pages, page, size, start, end, rows};
}

export function pageNumbers(page, pages) {
    const near = Array.from({length: Math.min(5, pages)}, (_, i) =>
        Math.max(1, Math.min(page - 2, pages - 4)) + i);
    return [...new Set([1, ...near, pages])];
}

export function pageBar(data, position, change) {
    const {page, pages, start, end, total, size} = data;
    const bar = document.createElement("nav");
    bar.className = "card-pages pages-" + position;
    bar.setAttribute("aria-label", "Card pages " + (position === "top" ? "above" : "below") + " results");
    const info = document.createElement("span");
    info.className = "page-count";
    const number = n => n.toLocaleString("en-US");
    info.textContent = `${number(start + 1)}–${number(end)} of ${number(total)} cards`;
    if (position === "top") info.setAttribute("role", "status");
    const label = document.createElement("label");
    label.append("Cards per page");
    const select = document.createElement("select");
    for (const n of sizes) select.add(new Option(String(n), String(n), false, n === size));
    select.onchange = () => change(1, Number(select.value), "select");
    label.append(select);
    bar.append(info, label);
    if (pages === 1) return bar;
    const buttons = document.createElement("div");
    buttons.className = "page-links";
    function button(text, name, target, kind) {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = text;
        b.setAttribute("aria-label", name);
        b.dataset.step = kind;
        if (page === target) b.setAttribute("aria-current", "page");
        b.disabled = target < 1 || target > pages;
        b.onclick = () => { if (target !== page) change(target, size, '[aria-current="page"]'); };
        buttons.append(b);
    }
    button("←", "Previous page", page - 1, "previous");
    let last = 0;
    for (const n of pageNumbers(page, pages)) {
        if (n > last + 1) {
            const gap = document.createElement("span");
            gap.textContent = "…";
            gap.setAttribute("aria-hidden", "true");
            buttons.append(gap);
        }
        button(String(n), "Page " + n, n, "number");
        last = n;
    }
    button("→", "Next page", page + 1, "next");
    bar.append(buttons);
    return bar;
}
