import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Providers } from "./providers";

const BASE = "https://tracewarden.aiazimara.com";

/**
 * Applies the stored theme before first paint so light-mode users never see a
 * dark flash while React hydrates. Mirrors the shape zustand persist writes to
 * localStorage["tracewarden-ui"].
 */
const THEME_INIT_SCRIPT = `(function(){try{var raw=localStorage.getItem("tracewarden-ui");var parsed=raw?JSON.parse(raw):null;var mode=(parsed&&parsed.state&&parsed.state.theme)||"dark";var light=mode==="light"||(mode==="system"&&window.matchMedia&&window.matchMedia("(prefers-color-scheme: light)").matches);var root=document.documentElement;root.dataset.theme=light?"light":"dark";root.classList.toggle("dark",!light);root.style.colorScheme=light?"light":"dark";}catch(e){}})();`;

export const metadata: Metadata = {
  metadataBase: new URL(BASE),
  title: { default: "TRACEWARDEN", template: "%s · TRACEWARDEN" },
  description: "Decentralized AI-agent security intelligence - evidence-grounded analysis, scored on the SAMURAI Bittensor subnet.",
  applicationName: "TRACEWARDEN",
  keywords: [
    "Bittensor subnet",
    "AI agent security",
    "decentralized intelligence",
    "TAO staking",
    "agent trace analysis",
    "prompt injection detection",
    "SAMURAI subnet",
  ],
  alternates: { canonical: "/" },
  openGraph: {
    title: "TRACEWARDEN",
    description: "Decentralized AI-agent security intelligence - evidence-grounded analysis, scored on an open Bittensor subnet.",
    siteName: "TRACEWARDEN",
    type: "website",
    url: BASE,
    locale: "en_US",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "TRACEWARDEN — agent security intelligence on Bittensor" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "TRACEWARDEN",
    description: "Decentralized AI-agent security intelligence on Bittensor.",
    images: ["/og.png"],
  },
  robots: { index: true, follow: true },
  other: {
    "geo.region": "GLOBAL",
    "geo.placename": "Internet - decentralized network",
    "content-language": "en",
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#080B12" },
    { media: "(prefers-color-scheme: light)", color: "#F5F7FB" },
  ],
  colorScheme: "light dark",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const orgJsonLd = JSON.stringify({
    "@context": "https://schema.org",
    "@type": "Organization",
    name: "TRACEWARDEN",
    url: BASE,
    description:
      "Decentralized AI-agent security intelligence network on Bittensor: evidence-grounded trace analysis by competing miners, verified by independent validators.",
    logo: `${BASE}/icons/icon-512.png`,
    sameAs: [],
  });

  return (
    <html lang="en" className="dark" data-theme="dark" data-contrast="normal" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: orgJsonLd }} />
      </head>
      <body className="min-h-screen antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-signal focus:px-3 focus:py-2 focus:text-obsidian-950"
        >
          Skip to main content
        </a>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
