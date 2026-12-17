import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { PwaRegister } from "@/components/PwaRegister";
import { SkipLink } from "@/components/SkipLink";
import { LangProvider } from "@/lib/i18n";
import { DEFAULT_LANG } from "@/lib/locale";
import "./globals.css";

const inter = Inter({ subsets: ["latin", "latin-ext", "cyrillic"], variable: "--font-inter", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: { default: "DemoLens — Analyze. Relive. Improve.", template: "%s · DemoLens" },
  description: "CS2 demo analysis, highlights and evidence-based coaching.",
  icons: { icon: "/icon.svg", apple: "/icons/apple-touch-icon.png" },
  appleWebApp: { capable: true, title: "DemoLens", statusBarStyle: "black-translucent" },
};

export const viewport: Viewport = { themeColor: "#0B0F1A", viewportFit: "cover", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang={DEFAULT_LANG} className={`${inter.variable} ${mono.variable}`}>
      <body className="font-sans">
        <LangProvider>
          <SkipLink />
          <PwaRegister />
          {children}
        </LangProvider>
      </body>
    </html>
  );
}
