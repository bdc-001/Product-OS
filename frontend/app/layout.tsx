import InitColorSchemeScript from "@mui/material/InitColorSchemeScript";
import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { AppProviders } from "./providers";
import { Shell } from "./shell";

// Loop type: Figtree across the whole product (code falls back to the system monospace). Bundled (OFL, app/fonts)
// rather than fetched from Google Fonts at build time, so a build never depends on that download.
const sans = localFont({
  src: [
    { path: "./fonts/Figtree-Variable.ttf", weight: "300 900", style: "normal" },
    { path: "./fonts/Figtree-Italic-Variable.ttf", weight: "300 900", style: "italic" },
  ],
  variable: "--font-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "Loop", template: "%s · Loop" },
  description: "Loop turns every release into launch-ready marketing: grounded in your code, approved by your team, filed in your Drive.",
  applicationName: "Loop",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#131216" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={sans.variable} suppressHydrationWarning>
      <body>
        <InitColorSchemeScript attribute="class" defaultMode="light" modeStorageKey="pos-mode" />
        <AppProviders>
          <Shell>{children}</Shell>
        </AppProviders>
      </body>
    </html>
  );
}
