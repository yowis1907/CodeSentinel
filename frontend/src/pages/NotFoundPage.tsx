import { ArrowLeft } from "lucide-react";
import { Brand } from "../components/ConsoleUI";
import { Link } from "react-router";

export function NotFoundPage() {
  return (
    <main className="auth-form">
      <div className="card motion-in grid gap-4">
        <Brand />
        <h1 className="page-title">Page not found</h1>
        <p className="mt-2 text-muted">This address does not match any page.</p>
        <Link to="/" className="control w-fit">
          <ArrowLeft size={17} aria-hidden="true" /> Back to overview
        </Link>
      </div>
    </main>
  );
}
