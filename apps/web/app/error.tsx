"use client";
import Link from "next/link";
import { useEffect } from "react";
import { Icon } from "@/components/ui";

export default function ErrorBoundary({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <div className="mx-auto max-w-lg py-16 text-center" role="alert">
      <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-[var(--shu-soft)] text-[var(--shu)]"><Icon name="alert" size={20} /></span>
      <h1 className="font-display mt-4 text-2xl">Something went wrong on this screen</h1>
      <p className="mt-2 text-sm text-[var(--ink-2)]">
        Your data is safe — agents run on the server and finished work is stored. Try again, or open the illustrative demo.
      </p>
      {error.digest && <p className="mt-2 font-mono text-xs text-[var(--ink-3)]">ref {error.digest}</p>}
      <div className="mt-6 flex flex-wrap justify-center gap-2">
        <button className="btn btn-primary" onClick={reset}><Icon name="refresh" /> Try again</button>
        <Link className="btn" href="/">Back to projects</Link>
      </div>
    </div>
  );
}
