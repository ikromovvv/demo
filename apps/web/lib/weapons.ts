const WEAPONS: Record<string, string> = {
  ak47: "AK-47", awp: "AWP", m4a1: "M4A4", m4a1_silencer: "M4A1-S", galilar: "Galil", famas: "FAMAS", aug: "AUG", sg556: "SG 553",
  ssg08: "SSG 08", scar20: "SCAR-20", g3sg1: "G3SG1", deagle: "Deagle", usp_silencer: "USP-S", hkp2000: "P2000", glock: "Glock",
  p250: "P250", fiveseven: "Five-SeveN", tec9: "Tec-9", elite: "Dual Berettas", cz75a: "CZ75", revolver: "R8", mac10: "MAC-10", mp9: "MP9",
  mp7: "MP7", mp5sd: "MP5-SD", ump45: "UMP-45", p90: "P90", bizon: "Bizon", nova: "Nova", xm1014: "XM1014", mag7: "MAG-7",
  sawedoff: "Sawed-Off", m249: "M249", negev: "Negev", hegrenade: "HE", inferno: "Molotov", knife: "Knife", taser: "Zeus",
};
export const weaponName = (w: string): string => WEAPONS[w] ?? w.toUpperCase();
