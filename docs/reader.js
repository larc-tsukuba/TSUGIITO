const bar = document.querySelector(".chapter-bar");
const menu = bar.querySelector("details");
const links = [...bar.querySelectorAll(".chapter-index a")];
const chapters = links.map(link => document.getElementById(link.hash.slice(1)));
const label = bar.querySelector(".chapter-current");
let current;
function highlight() {
    const edge = bar.getBoundingClientRect().bottom + 24;
    let index = 0;
    for (const [i, chapter] of chapters.entries()) {
        if (chapter.getBoundingClientRect().top <= edge) index = i;
    }
    if (window.scrollY + innerHeight >= document.documentElement.scrollHeight - 2) index = chapters.length - 1;
    if (current === index) return;
    current = index;
    label.textContent = links[index].textContent;
    for (const a of bar.querySelectorAll("a:not(.top-link)")) {
        if (a.hash === links[index].hash) a.setAttribute("aria-current", "location");
        else a.removeAttribute("aria-current");
    }
}
document.addEventListener("click", e => {
    if (menu.open && (!menu.contains(e.target) || e.target.closest("a"))) menu.open = false;
});
document.addEventListener("keydown", e => {
    if (e.key === "Escape" && menu.open) {
        menu.open = false;
        menu.querySelector("summary").focus({preventScroll:true});
    }
});
document.addEventListener("focusin", e => {
    if (!menu.contains(e.target)) menu.open = false;
});
window.addEventListener("scroll", highlight, {passive:true});
window.addEventListener("resize", highlight);
window.addEventListener("pageshow", highlight);
highlight();
