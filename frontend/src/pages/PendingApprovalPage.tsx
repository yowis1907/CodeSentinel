import { Link } from "react-router";
import { Brand } from "../components/ConsoleUI";

export function PendingApprovalPage() {
  return (
    <main className="min-h-screen grid place-items-center p-6">
      <section className="card motion-in max-w-md">
        <Brand />
        <h1 className="mt-6 text-2xl font-semibold">Awaiting admin approval</h1>
        <p className="mt-2 text-muted">Your access request has been sent. You can sign in after an admin approves it.</p>
        <Link className="control mt-6" to="/login">Back to sign in</Link>
      </section>
    </main>
  );
}
