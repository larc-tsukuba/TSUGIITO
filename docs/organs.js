const ORGAN_ICON = {
    "MP:0005386": `<ellipse cx="28" cy="28" rx="12" ry="7" fill="#333"/><circle cx="39" cy="26" r="5.5" fill="#333"/><circle cx="37" cy="20" r="3.2" fill="#333" stroke="#fff"/><circle cx="42" cy="25" r="1" fill="#fff"/><path d="M16 28 C13 28 12 24 13 21" fill="none" stroke="#333" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M3 21 H9 M2 28 H9 M4 35 H11" fill="none" stroke="#333" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>`,
    "MP:0003631": `<circle cx="24" cy="22" r="7" fill="#333"/><path d="M24 29 V44 M24 15 L14 6 M24 15 L34 6 M17 22 L6 20 M31 22 L42 20" stroke="#333" stroke-width="2.5"/>`,
    "MP:0005389": `<circle cx="18" cy="28" r="8" fill="none" stroke="#333" stroke-width="2.5"/><path d="M18 36 V46 M13 41 H23" stroke="#333" stroke-width="2.5"/><circle cx="32" cy="20" r="7" fill="none" stroke="#333" stroke-width="2.5"/><path d="M37 15 L45 7 M39 7 H45 V13" stroke="#333" stroke-width="2.5" fill="none"/>`,
    "MP:0005376": `<path d="M24 4 C26 12 36 18 36 29 C36 37 31 43 24 43 C17 43 12 37 12 29 C12 23 16 20 18 15 C20 19 22 20 23 18 C24 14 23 9 24 4 Z" fill="none" stroke="#333" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M24 43 C20 43 18 39 18 35 C18 31 22 29 24 25 C26 29 30 31 30 35 C30 39 28 43 24 43 Z" fill="#333"/>`,
    "MP:0005397": `<circle cx="16" cy="18" r="8" fill="none" stroke="#333" stroke-width="2.5"/><circle cx="16" cy="18" r="3" fill="#333"/><circle cx="33" cy="22" r="8" fill="none" stroke="#333" stroke-width="2.5"/><circle cx="33" cy="22" r="3" fill="#333"/><circle cx="23" cy="36" r="8" fill="none" stroke="#333" stroke-width="2.5"/><circle cx="23" cy="36" r="3" fill="#333"/>`,
    "MP:0005390": `<path d="M12 8 C6 8 6 16 11 16 L31 36 C28 42 34 46 38 42 C42 38 40 32 34 33 L14 13 C18 9 14 6 12 8 Z M9 11 C4 12 6 20 11 17 M37 39 C42 42 44 34 38 33" fill="none" stroke="#333" stroke-width="2.5"/>`,
    "MP:0005391": `<path d="M4 24 C12 10 36 10 44 24 C36 38 12 38 4 24 Z" fill="none" stroke="#333" stroke-width="2.5"/><circle cx="24" cy="24" r="7" fill="#333"/><circle cx="26" cy="22" r="2" fill="#fff"/>`,
    "MP:0005387": `<path d="M24 20 V44 M24 20 L10 6 M24 20 L38 6 M14 10 L18 6 M34 10 L30 6" stroke="#333" stroke-width="3" fill="none" stroke-linecap="round"/>`,
    "MP:0005378": `<rect x="6" y="18" width="36" height="12" rx="2" fill="none" stroke="#333" stroke-width="2.5"/><path d="M12 18 V24 M18 18 V22 M24 18 V24 M30 18 V22 M36 18 V24" stroke="#333" stroke-width="2"/>`,
    "MP:0005375": `<circle cx="24" cy="24" r="16" fill="none" stroke="#333" stroke-width="2.5"/><circle cx="24" cy="24" r="9" fill="#333" fill-opacity="0.15"/><circle cx="34" cy="16" r="3" fill="#333"/>`,
    "MP:0005377": `<path d="M18 14 C18 4 34 4 34 16 C34 24 26 26 26 34 C26 40 18 42 16 36" fill="none" stroke="#333" stroke-width="2.5"/><path d="M24 14 C24 10 30 10 30 16 C30 20 26 20 26 26" fill="none" stroke="#333" stroke-width="2"/>`,
    "MP:0010771": `<path d="M6 30 H42 M6 38 H42" stroke="#333" stroke-width="2.5"/><path d="M14 30 C14 20 10 18 12 8 M24 30 C24 20 20 18 22 8 M34 30 C34 20 30 18 32 8" fill="none" stroke="#333" stroke-width="2.5" stroke-linecap="round"/>`,
    "MP:0005385": `<path d="M24 42 C8 30 4 20 10 13 C15 8 22 11 24 16 C26 11 33 8 38 13 C44 20 40 30 24 42 Z" fill="#333"/>`,
    "MP:0005371": `<ellipse cx="24" cy="32" rx="9" ry="8" fill="#333"/><circle cx="11" cy="22" r="4" fill="#333"/><circle cx="19" cy="14" r="4" fill="#333"/><circle cx="29" cy="14" r="4" fill="#333"/><circle cx="37" cy="22" r="4" fill="#333"/>`,
    "MP:0005382": `<path d="M12 20 C12 8 36 8 36 20 C36 26 32 28 32 32 V38 H16 V32 C16 28 12 26 12 20 Z" fill="none" stroke="#333" stroke-width="2.5"/><circle cx="19" cy="21" r="3" fill="#333"/><circle cx="29" cy="21" r="3" fill="#333"/><path d="M20 38 V43 M24 38 V43 M28 38 V43" stroke="#333" stroke-width="2"/>`,
    "MP:0005379": `<circle cx="24" cy="24" r="8" fill="none" stroke="#333" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="24" cy="24" r="2.5" fill="#333"/><path d="M24 14 V4 M20 8 L24 4 L28 8" fill="none" stroke="#333" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="20" cy="36" r="1.8" fill="#333"/><circle cx="28" cy="36" r="1.8" fill="#333"/><path d="M6 44 C18 40 30 40 42 44" stroke="#333" stroke-width="3" fill="none" stroke-linecap="round"/>`,
    "MP:0005367": `<path d="M30 8 C16 8 10 20 14 30 C17 38 26 40 30 34 C27 30 27 26 30 24 C36 20 38 8 30 8 Z" fill="none" stroke="#333" stroke-width="2.5"/><path d="M30 24 V44" stroke="#333" stroke-width="2.5"/>`,
    "MP:0001186": `<circle cx="24" cy="24" r="16" fill="none" stroke="#333" stroke-width="2.5"/><path d="M24 8 A16 16 0 0 1 24 40 Z" fill="#333"/>`,
    "MP:0010768": `<path d="M24 6 V42 M10 18 H38" stroke="#333" stroke-width="3" stroke-linecap="round"/>`,
    "MP:0005380": `<path d="M24 10 C10 10 8 36 22 38 C34 40 38 28 32 22 C28 18 24 20 24 10 Z" fill="none" stroke="#333" stroke-width="2.5"/><circle cx="29" cy="28" r="2" fill="#333"/>`,
    // digestive/alimentary: oesophagus, stomach and duodenum
    "MP:0005381": `<path d="M20 4 V15" stroke="#333" stroke-width="4" stroke-linecap="round"/><path d="M18 13 C10 17 8 26 10 33 C12 41 22 45 30 42 C37 39 41 32 39 25 C37 19 31 18 28 22 C26 25 22 24 22 19 V13 Z" fill="#333"/><path d="M37 34 C40 36 41 40 45 40" fill="none" stroke="#333" stroke-width="3" stroke-linecap="round"/>`,
    // liver/biliary: liver and gallbladder
    "MP:0005370": `<path d="M4 16 C4 10 10 8 20 9 C30 10 40 8 44 11 C45 15 38 21 30 26 C22 31 13 34 8 30 C4 27 4 21 4 16 Z" fill="#333"/><path d="M22 11 C23 18 22 24 18 31" stroke="#fff" stroke-width="1.5" fill="none"/><path d="M25 30 V34 C25 40 33 42 33 36 V33" fill="none" stroke="#333" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>`,
    // muscle: a flexed arm
    "MP:0005369": `<path d="M4 44 V32 C6 24 14 20 21 24 C23 18 27 15 29 13 L28 7 C29 3 37 3 39 6 L41 13 C44 22 43 35 36 40 C28 45 15 45 4 44 Z" fill="#333"/><path d="M13 30 C16 27 20 27 23 30" stroke="#fff" stroke-width="1.5" fill="none" stroke-linecap="round"/>`,
    // respiratory: trachea, bronchi and lungs
    "MP:0005388": `<path d="M24 4 V20 M24 20 L19 25 M24 20 L29 25" fill="none" stroke="#333" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M20 15 C13 13 6 24 6 35 C6 42 11 44 16 42 L20 40 Z" fill="#333"/><path d="M28 15 C35 13 42 24 42 35 C42 42 37 44 32 42 L28 40 Z" fill="#333"/>`,
};
const MOUSE_ICON = `<ellipse cx="22" cy="28" rx="16" ry="9" fill="#333"/><circle cx="37" cy="25" r="7" fill="#333"/><circle cx="35" cy="18" r="4" fill="#333" stroke="#fff"/><circle cx="42" cy="19" r="4" fill="#333" stroke="#fff"/><circle cx="42" cy="25" r="1.2" fill="#fff"/><path d="M6 28 C2 28 0 22 2 18" stroke="#333" stroke-width="2.5" fill="none"/>`;

/** Organ-system pictogram by MP top-level id (mouse when unknown). */
export function organIcon(id, size = 40) {
    const body = ORGAN_ICON[id] || MOUSE_ICON;
    return `<svg class="organ-icon" viewBox="0 0 48 48" width="${size}" height="${size}" aria-hidden="true">${body}</svg>`;
}
