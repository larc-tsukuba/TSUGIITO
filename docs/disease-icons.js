import {organIcon} from "./organs.js";

// Shared pictograms follow the clinical sequence in Byoki ga Mieru.
// The metabolic and endocrine categories keep their separate search targets.
export const featured = new Map([
    ["group:MONDO:0004335", "Digestive diseases"],
    ["group:MONDO:0004995", "Cardiovascular diseases"],
    ["group:TSUGIITO:metabolic", "Metabolic diseases"],
    ["group:MONDO:0005151", "Endocrine diseases"],
    ["group:MONDO:0005087", "Respiratory diseases"],
    ["group:MONDO:0005570", "Blood diseases"],
    ["group:MONDO:0005046", "Immune system diseases"],
    ["group:MONDO:0005071", "Nervous system diseases"],
    ["group:MONDO:0002118", "Kidney and urinary tract diseases"],
    ["group:MONDO:0005039", "Reproductive system diseases"],
    ["group:MONDO:0002081", "Musculoskeletal diseases"],
    ["group:MONDO:0024458", "Visual system diseases"],
    ["group:MONDO:0002409", "Auditory system diseases"],
    ["group:MONDO:0002051", "Integumentary system diseases"]
]);

// The same anatomical symbol can illustrate two separate search routes.
// This dictionary is for display only. It is never an MP–HPO mapping.
const organs = {
    "0002022":"0005391", "0002051":"0010771", "0002081":"0005390",
    "0002118":"0005367", "0002409":"0005377", "0004335":"0005381",
    "0004995":"0005385", "0005039":"0005389", "0005046":"0005387",
    metabolic:"0005376", "0005066":"0005376", "0005071":"0003631", "0005087":"0005388",
    "0005151":"0005379", "0005570":"0005397", "0024458":"0005391",
    "0024623":"0005377"
};
const symbols = {
    diabetes:'<path fill="#333" d="M24 4C22 10 10 21 10 29a14 14 0 0 0 28 0C38 21 26 10 24 4Z"/><path stroke="white" d="M16 29a8 8 0 0 0 8 8"/>',
    orphanet:'<circle cx="21" cy="20" r="13"/><path d="m31 30 11 11M21 13v14m-7-7h14"/>',
    // Mental health, syndromes, breast, connective tissue.
    "0002025":'<path d="M16 43v-7H9v-8H5l5-9a15 15 0 1 1 26 10v14M18 20q2-8 8-5t-1 9q-5 2-4-3"/>',
    "0002254":'<circle cx="24" cy="11" r="6"/><circle cx="10" cy="35" r="6"/><circle cx="38" cy="35" r="6"/><path d="m20 16-7 13m15-13 7 13M16 35h16"/>',
    "0002657":'<path d="M13 5v38M13 12q16 17 25 15c0 14-19 16-25 6M38 27h3"/>',
    "0003900":'<path d="M5 15Q14 4 24 15T43 15M5 24Q14 13 24 24T43 24M5 33Q14 22 24 33T43 33"/>',
    "0005137":'<path d="M24 15C6 4 3 29 17 41l7-2 7 2C45 29 42 4 24 15ZM24 14Q23 4 34 5Q34 14 24 14Z"/>',
    "0006858":'<path d="M5 23Q16 10 24 16Q32 10 43 23Q24 44 5 23ZM5 23q19 4 38 0"/>',
    "0019303":'<circle cx="24" cy="24" r="18"/><path d="M24 12v13l9 5"/>',
    "0020683":'<path fill="#333" d="M27 4 10 27h12l-3 17 19-25H26Z"/>',
    "0021147":'<circle cx="24" cy="24" r="19"/><circle cx="18" cy="17" r="5"/><path d="M29 16q12 14-5 18q-9 2-8-7l8 1"/>',
    "0021166":'<path d="M4 24h9l6-16 10 32 6-16h9"/>',
    "0024322":'<path d="m24 23-11-9m11 9 11-9M24 23v12"/><circle cx="10" cy="11" r="5"/><circle cx="38" cy="11" r="5"/><rect x="19" y="34" width="10" height="10"/>',
    "0044970":'<ellipse cx="24" cy="24" rx="20" ry="12" transform="rotate(-30 24 24)"/><path d="m13 22 7 8-2-13 11 9-2-13 8 9"/>',
    "0045024":'<path d="M17 8q6-6 13 0 11-1 10 10 7 6 0 13 0 9-11 9-8 7-14-1-10 0-8-11-6-7 2-12-1-8 8-8Z"/><g fill="#333" stroke="none"><circle cx="18" cy="19" r="5"/><circle cx="30" cy="22" r="4"/><circle cx="23" cy="31" r="5"/></g>',
    "0100081":'<path fill="#333" d="M36 34A17 17 0 0 1 17 6a19 19 0 1 0 19 28Z"/><path d="M28 10h11L28 21h11"/>',
    "0700003":'<circle cx="21" cy="8" r="5"/><path d="M14 43V23q2-14 13-5v6q13 6 6 14h-6v5M17 28q6 8 14 4"/>',
    "0700007":'<circle cx="24" cy="24" r="18"/><path d="M17 18a7 7 0 1 1 10 6q-3 1-3 5m0 5v1"/>',
    "7770009":'<path d="M13 5c0 19 22 19 22 38M35 5c0 19-22 19-22 38M15 10h18M19 17h10M19 31h10M15 38h18"/>',
    "7770010":'<circle cx="24" cy="24" r="10"/><path d="M24 3v6m0 30v6M3 24h6m30 0h6M9 9l4 4m22 22 4 4m0-30-4 4M9 39l4-4"/>',
    "7770011":'<circle cx="24" cy="24" r="6"/><circle cx="10" cy="10" r="5"/><circle cx="38" cy="10" r="5"/><circle cx="24" cy="40" r="4"/><path d="m14 14 6 6m8 0 6-6M24 30v6"/>'
};

// Pair positions by shared artwork only. Additional categories stay in their own lists.
export function categoryOrder(ids) {
    const available = new Set(ids);
    const pairs = [...featured.keys()].filter(id=>available.has(id));
    return {
        diseases:[...pairs,...ids.filter(id=>!featured.has(id))],
        phenotypes:pairs.map(id=>"MP:"+organs[id.split(":").at(-1)])
    };
}

export function diseaseIcon(group, size=36) {
    const code=group.split(":").at(-1);
    if (organs[code]) return organIcon("MP:"+organs[code],size);
    const body=symbols[code];
    if (!body) return "";
    return '<svg class="organ-icon" aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 48 48" fill="none" stroke="#333" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">'+body+'</svg>';
}
