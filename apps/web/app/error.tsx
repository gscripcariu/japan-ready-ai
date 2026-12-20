"use client";
import Link from "next/link";

export default function ErrorPage({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <div className="panel mx-auto max-w-xl p-6" role="alert">
      <div className="eyebrow">Something went wrong</div>
      <h1 className="mt-1 text-xl font-semibold">This page could not be displayed</h1>
      <p className="mt-2 text-sm text-[var(--ink-2)]">{error.message}</p>
      <div className="mt-4 flex gap-2">
        <button className="btn btn-primary" onClick={reset}>Try again</button>
        <Link className="btn btn-ghost" href="/">Back to dashboard</Link>
      </div>
    </div>
  );
}
