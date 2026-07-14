// Item code helpers — mirror of backend catalog.
// Kain:    GRAMASI-YARN[-MESIN]        (no color)
// Celupan: GRAMASI-YARN-COLOR
export const FABRIC_CODES = { "240": "240", "280": "280", "RIB": "RIB" };
export const YARN_CODES = {
  "DMC": "DMC", "SUNSON": "SUN", "DMC Hitam": "DMH", "Pull PE": "PPE", "Rib Warna": "RIB",
};
export const GRAMMAGE_YARNS = {
  "240": ["DMC", "SUNSON", "DMC Hitam"],
  "280": ["Pull PE"],
  "RIB": ["Rib Warna"],
};
export const YARN_NO_MESIN = ["DMC Hitam", "Pull PE", "Rib Warna"];
export const MESIN_OPTIONS = ["34", "36"];
export const COLOR_CODES = {
  "HITAM 516": "HTM5", "MOCA 38": "MOC38", "MAROON": "MRN", "NEVY": "NEV",
  "H. BOTOL": "HBTL", "UNGU MD": "UNGMD", "KUBUS": "KBS", "PUTIH 138": "PTH13",
  "CREAM": "CRM", "PINK DUSTY 15": "PKD15", "ARMY": "ARM", "KUNING": "KNG",
  "PINK BABY": "PKB", "MERAH CABE": "MRC", "DENIM NEW": "DNW", "LAZIO": "LZO",
  "HIJAU MINT": "HJM", "H. MINT NEW": "HMNW", "CREAM NEW74": "CRN74", "TARO": "TRO",
  "COKLAT KOPI": "CKK", "MERAH BATA": "MRB", "MAROON NEW": "MRNW", "ABU DENIM 40": "ABD40",
  "BEIGIE 105": "BG105", "OLIVE": "OLV", "BURGUNDY 59": "BUR59", "POLRI 24": "PLR24",
  "BIRU PERSIB": "BRP", "OLIVE NEW": "OLVN", "DARK GREY": "DKG", "FANTA": "FNT",
  "NEVY TUA": "NVTU",
};
const FABRIC_BY_CODE = Object.fromEntries(Object.entries(FABRIC_CODES).map(([k, v]) => [v, k]));
const YARN_BY_CODE = Object.fromEntries(Object.entries(YARN_CODES).map(([k, v]) => [v, k]));
const COLOR_BY_CODE = Object.fromEntries(Object.entries(COLOR_CODES).map(([k, v]) => [v, k]));

export const FABRICS = Object.keys(FABRIC_CODES);
export const YARNS = Object.keys(YARN_CODES);
export const COLORS = Object.keys(COLOR_CODES);

const gc = (g) => FABRIC_CODES[g] || (g || "").slice(0, 3).toUpperCase();
const yc = (y) => (y ? (YARN_CODES[y] || y.slice(0, 3).toUpperCase()) : "");
const cc = (c) => COLOR_CODES[c] || (c || "").replace(/\s/g, "").slice(0, 3).toUpperCase();

// Kain code (with optional mesin)
export function makeKainCode(gramasi, yarn, mesin) {
  const m = (mesin || "").trim();
  return m ? `${gc(gramasi)}-${yc(yarn)}-${m}` : `${gc(gramasi)}-${yc(yarn)}`;
}
// Celupan code (with color)
export function makeItemCode(gramasi, yarn, color) {
  const y = yc(yarn);
  return y ? `${gc(gramasi)}-${y}-${cc(color)}` : `${gc(gramasi)}-${cc(color)}`;
}

export function decodeItemCode(code) {
  if (!code || !code.includes("-")) return null;
  const parts = code.toUpperCase().split("-");
  if (parts.length === 3) {
    const g = FABRIC_BY_CODE[parts[0]], y = YARN_BY_CODE[parts[1]];
    if (COLOR_BY_CODE[parts[2]] && g) return { item_code: code.toUpperCase(), fabric_type: g, yarn: y, color: COLOR_BY_CODE[parts[2]], kind: "celupan" };
    if (g && y) return { item_code: code.toUpperCase(), fabric_type: g, yarn: y, mesin: parts[2], kind: "kain" };
    return null;
  }
  if (parts.length === 2) {
    const g = FABRIC_BY_CODE[parts[0]], y = YARN_BY_CODE[parts[1]];
    if (g && y) return { item_code: code.toUpperCase(), fabric_type: g, yarn: y, kind: "kain" };
    return null;
  }
  return null;
}

export const ITEM_CODE_PATTERN = /^[A-Z0-9]{2,6}(-[A-Z0-9]{2,6}){1,2}$/;
