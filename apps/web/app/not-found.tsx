import Link from "next/link";

export default function NotFound() {
  return (
    <div className="panel mx-auto max-w-xl p-6">
      <div className="eyebrow">404</div>
      <h1 className="mt-1 text-xl font-semibold">Page not found</h1>
      <Link className="btn btn-primary mt-4" href="/">Back to dashboard</Link>
    </div>
  );
}
