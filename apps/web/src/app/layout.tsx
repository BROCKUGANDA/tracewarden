import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  metadataBase: new URL("https://tracewarden.aiazimara.com"),
  title: { default: "SAMURAI", template: "%s · SAMURAI" },
  description: "Decentralized AI-agent security intelligence - evidence-grounded analysis, scored on the open SAMURAI Bittensor subnet.",
  applicationName: "SAMURAI",
  openGraph: {
    title: "SAMURAI",
    description: "Decentralized AI-agent security intelligence - evidence-grounded analysis, scored on an open Bittensor subnet.",
    siteName: "SAMURAI",
    type: "website",
  },
};

export const viewport: Viewport = {
  themeColor: "#080B12",
  colorScheme: "dark",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark" data-contrast="normal" suppressHydrationWarning>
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
