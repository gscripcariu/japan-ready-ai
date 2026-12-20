import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-lg py-16 text-center">
      <div className="font-display text-6xl text-[var(--shu)]">404</div>
      <h1 className="font-display mt-3 text-2xl">This page does not exist</h1>
      <p className="mt-2 text-sm text-[var(--ink-2)]">ページが見つかりません。 The link may be outdated.</p>
      <div className="mt-6 flex justify-center gap-2">
        <Link className="btn btn-primary" href="/">Back to projects</Link>
        <Link className="btn" href="/new">Start an analysis</Link>
      </div>
    </div>
  );
}
