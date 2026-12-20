import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Nav } from "@/components/ui";
import "./globals.css";

export const metadata: Metadata = {
  title: "Japan-Ready AI",
  description: "Evidence-first market-entry intelligence: Romanian food producers → Japanese buyers.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Nav />
        <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">{children}</main>
        <footer className="mx-auto max-w-6xl px-6 pb-10 text-xs text-[var(--ink-2)]">
          AI identifies opportunities. Human expertise validates them. Commercial engagement converts them.
        </footer>
      </body>
    </html>
  );
}
