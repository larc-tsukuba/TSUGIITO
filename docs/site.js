import {setupContact} from "./contact.js?v=7";

// Utility links live in the peach margin, outside the logo and search panel.
const header = document.createElement("header");
header.className = "site-links";
const nav = document.createElement("nav");
nav.setAttribute("aria-label","Help and guidance");
for (const [href,label] of [
    ["./","Home"], ["guide.html","How to use"], ["notes.html","Documents"],
    ["download.html","Use in AI chat"], ["guide.html#contact","Contact"]
]) {
    const link = document.createElement("a");
    link.href = href;
    link.textContent = label;
    nav.append(link);
}
// Reuse the early request on the results page. The home page also reads this promise.
export const siteManifest = typeof resultManifest !== "undefined" ? resultManifest
    : fetch("data/manifest.json", {cache:"no-cache"})
        .then(response => response.ok ? response.json() : null).catch(() => null);
const release = document.createElement("span");
release.className = "site-release";
const version = document.createElement("span");
const github = document.createElement("a");
github.href = "https://github.com/larc-tsukuba/TSUGIITO";
github.textContent = "GitHub";
release.append(version, github);
siteManifest.then(manifest => {
    const date = manifest?.release || manifest?.built;
    if (!date) return;
    version.textContent = "version " + date + " (";
    release.append(")");
});
nav.append(release);
header.append(nav);
document.querySelector(".wrap").prepend(header);
setupContact(nav.querySelector('[href="guide.html#contact"]'));
