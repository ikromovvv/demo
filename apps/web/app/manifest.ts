import type { MetadataRoute } from "next";
import { DEFAULT_LANG } from "@/lib/locale";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "DemoLens",
    short_name: "DemoLens",
    description: "CS2 demo analysis, highlights and evidence-based coaching.",
    lang: DEFAULT_LANG,
    start_url: "/dashboard",
    scope: "/",
    display: "standalone",
    orientation: "any",
    background_color: "#0B0F1A",
    theme_color: "#0B0F1A",
    categories: ["games", "sports"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Matches", url: "/matches", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
      { name: "Leaderboard", url: "/leaderboard", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
    ],
  };
}
