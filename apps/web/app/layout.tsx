import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Nav } from "@/components/ui";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Japan-Ready OS", template: "%s · Japan-Ready OS" },
  description:
    "Evidence-first multi-agent market-entry intelligence: Romanian premium-food producers → verified Japanese buyers.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#f6f3ec" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-[var(--ink)] focus:px-3 focus:py-2 focus:text-[var(--paper)]">
          Skip to content
        </a>
        <Nav />
        <main id="main" className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-8">{children}</main>
        <footer className="no-print mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] px-4 py-6 text-xs text-[var(--ink-3)] sm:px-6">
          <span>AI identifies opportunities. Human expertise validates them. Commercial engagement converts them.</span>
          <span>Nothing is ever sent by the platform · 送信は必ず人の承認後</span>
        </footer>
      </body>
    </html>
  );
}
