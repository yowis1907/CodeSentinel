import { Link } from "react-router";

export function NotFoundPage() {
  return (
    <main className="mx-auto max-w-xl px-4 py-24">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-2 text-muted">This address does not match any page.</p>
      <Link to="/scans" className="mt-6 inline-block text-accent underline">
        Go to your scans
      </Link>
    </main>
  );
}
