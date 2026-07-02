// Item code helpers — mirror of backend catalog so the UI can resolve without network calls.
export const FABRIC_CODES = {
  Cotton: "COT", Polyester: "POL", Rayon: "RAY",
  Linen: "LIN", Silk: "SLK", Denim: "DEN", Wool: "WOL",
};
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
const COLOR_BY_CODE = Object.fromEntries(Object.entries(COLOR_CODES).map(([k, v]) => [v, k]));

export const FABRICS = Object.keys(FABRIC_CODES);
export const COLORS = Object.keys(COLOR_CODES);

export function makeItemCode(fabric, color) {
  const fc = FABRIC_CODES[fabric] || fabric.slice(0, 3).toUpperCase();
  const cc = COLOR_CODES[color] || color.replace(/\s/g, "").slice(0, 3).toUpperCase();
  return `${fc}-${cc}`;
}

export function decodeItemCode(code) {
  if (!code || !code.includes("-")) return null;
  const [fc, cc] = code.toUpperCase().split("-");
  const f = FABRIC_BY_CODE[fc]; const c = COLOR_BY_CODE[cc];
  if (!f || !c) return null;
  return { item_code: code.toUpperCase(), fabric_type: f, color: c };
}

export const ITEM_CODE_PATTERN = /^[A-Z]{3}-[A-Z]{3}$/;
