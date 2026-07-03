// Item code helpers — mirror of backend catalog so the UI can resolve without network calls.
// Item code format: GRAMASI-YARN-COLOR (e.g. 280-SUN-HTM5)
export const FABRIC_CODES = {
  "280": "280", "230": "230", "200": "200",
};
export const YARN_CODES = {
  "Sunson": "SUN", "DMC": "DMC", "SuperBTX": "SBX", "Unico": "UNI", "Jawa": "JAW",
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
const YARN_BY_CODE = Object.fromEntries(Object.entries(YARN_CODES).map(([k, v]) => [v, k]));
const COLOR_BY_CODE = Object.fromEntries(Object.entries(COLOR_CODES).map(([k, v]) => [v, k]));

export const FABRICS = Object.keys(FABRIC_CODES);
export const YARNS = Object.keys(YARN_CODES);
export const COLORS = Object.keys(COLOR_CODES);

export function makeItemCode(gramasi, yarn, color) {
  const gc = FABRIC_CODES[gramasi] || (gramasi || "").slice(0, 3).toUpperCase();
  const yc = yarn ? (YARN_CODES[yarn] || yarn.slice(0, 3).toUpperCase()) : "";
  const cc = COLOR_CODES[color] || (color || "").replace(/\s/g, "").slice(0, 3).toUpperCase();
  return yc ? `${gc}-${yc}-${cc}` : `${gc}-${cc}`;
}

export function decodeItemCode(code) {
  if (!code || !code.includes("-")) return null;
  const parts = code.toUpperCase().split("-");
  if (parts.length === 3) {
    const g = FABRIC_BY_CODE[parts[0]]; const y = YARN_BY_CODE[parts[1]]; const c = COLOR_BY_CODE[parts[2]];
    if (!g || !c) return null;
    return { item_code: code.toUpperCase(), fabric_type: g, yarn: y, color: c };
  }
  if (parts.length === 2) {
    const g = FABRIC_BY_CODE[parts[0]]; const c = COLOR_BY_CODE[parts[1]];
    if (!g || !c) return null;
    return { item_code: code.toUpperCase(), fabric_type: g, color: c };
  }
  return null;
}

export const ITEM_CODE_PATTERN = /^[A-Z0-9]{2,5}-[A-Z0-9]{2,5}-[A-Z0-9]{2,5}$/;
