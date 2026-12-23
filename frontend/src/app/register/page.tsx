"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { GitCommit } from "lucide-react";
import { register } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const [orgName, setOrgName] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);

    const result = await register(email, password, orgName, fullName || undefined);
    setLoading(false);

    if (result.ok) {
      router.push("/dashboard");
    } else {
      setError(result.error || "Registration failed");
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-ink-950 px-6">
      <div className="w-full max-w-sm">
        <Link href="/" className="mb-8 flex items-center justify-center gap-2">
          <GitCommit className="text-trace" size={20} />
          <span className="font-display text-lg font-bold text-ash-100">DevMind</span>
        </Link>

        <div className="rounded-2xl border border-ink-700 bg-ink-900/40 p-6">
          <h1 className="mb-6 font-display text-xl font-bold text-ash-100">Create your organization</h1>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs text-ash-500">Organization name</label>
              <input
                required
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                placeholder="Acme Engineering"
                className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-ash-500">Your name</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 focus:border-trace focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-ash-500">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 focus:border-trace focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-ash-500">Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 focus:border-trace focus:outline-none"
              />
              <p className="mt-1 text-xs text-ash-700">At least 8 characters</p>
            </div>

            {error && <p className="text-sm text-red-400">{error}</p>}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-trace py-2 text-sm font-medium text-ink-950 transition hover:bg-trace-bright disabled:opacity-50"
            >
              {loading ? "Creating account..." : "Create account"}
            </button>
          </form>
        </div>

        <p className="mt-4 text-center text-sm text-ash-500">
          Already have an account?{" "}
          <Link href="/login" className="text-trace hover:text-trace-bright">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
