// Regenerates the PNG app icons from public/icon.svg:  node scripts/make-icons.mjs
import sharp from "sharp";
import { readFileSync } from "node:fs";

const svg = readFileSync("public/icon.svg");
const out = (name, size, pad = 0) => {
  const inner = Math.round(size * (1 - 2 * pad));
  return sharp(svg, { density: 384 }).resize(inner, inner).extend({
    top: Math.round((size - inner) / 2), bottom: size - inner - Math.round((size - inner) / 2),
    left: Math.round((size - inner) / 2), right: size - inner - Math.round((size - inner) / 2),
    background: "#0B0F1A",
  }).png().toFile(`public/icons/${name}`);
};
await out("icon-192.png", 192);
await out("icon-512.png", 512);
await out("maskable-512.png", 512, 0.12); // the launcher may crop to a circle: keep the logo inside the safe zone
await out("apple-touch-icon.png", 180);
console.log("icons written");
