"use client";

import { useEffect, useState } from "react";
import { RefreshCw, Plus } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { AppNav } from "@/components/app-nav";
import { useRequireAuth } from "@/hooks/use-require-auth";

interface Repository {
  id: string;
  github_owner: string;
  github_name: string;
  default_branch: string;
  is_syncing: boolean;
  last_synced_at: string | null;
}

export default function RepositoriesPage() {
  const authChecked = useRequireAuth();
  const [repos, setRepos] = useState<Repository[]>([]);
  const [owner, setOwner] = useState("");
  const [name, setName] = useState("");
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadRepos() {
    const res = await apiFetch("/api/v1/repositories");
    if (res.ok) setRepos(await res.json());
  }

  useEffect(() => {
    if (!authChecked) return;
    loadRepos().catch(() => setError("Sign in to see connected repositories."));
  }, [authChecked]);

  async function handleConnect(e: React.FormEvent) {
    e.preventDefault();
    if (!owner.trim() || !name.trim()) return;

    const res = await apiFetch("/api/v1/repositories", {
      method: "POST",
      body: JSON.stringify({ github_owner: owner, github_name: name }),
    });
    if (res.ok) {
      setOwner("");
      setName("");
      await loadRepos();
    } else {
      setError("Couldn't connect that repository. Check the owner/name and try again.");
    }
  }

  async function handleSync(id: string) {
    setSyncingId(id);
    try {
      await apiFetch(`/api/v1/repositories/${id}/sync`, { method: "POST" });
      await loadRepos();
    } finally {
      setSyncingId(null);
    }
  }

  if (!authChecked) return null;

  return (
    <main className="min-h-screen bg-ink-950">
      <AppNav />
      <div className="mx-auto max-w-3xl px-6 py-10">
        <h1 className="mb-6 font-display text-2xl font-bold text-ash-100">Repositories</h1>

        <form onSubmit={handleConnect} className="mb-8 flex gap-2">
          <input
            value={owner}
            onChange={(e) => setOwner(e.target.value)}
            placeholder="owner (e.g. anthropics)"
            className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
          />
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="repo name"
            className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
          />
          <button
            type="submit"
            className="flex items-center gap-1 rounded-lg bg-trace px-4 py-2 text-sm font-medium text-ink-950 transition hover:bg-trace-bright"
          >
            <Plus size={14} /> Connect
          </button>
        </form>

        {error && <p className="mb-4 text-sm text-ash-500">{error}</p>}

        <div className="space-y-2">
          {repos.map((r) => (
            <div
              key={r.id}
              className="flex items-center justify-between rounded-lg border border-ink-700 bg-ink-900/40 px-4 py-3"
            >
              <div>
                <div className="font-mono text-sm text-ash-100">
                  {r.github_owner}/{r.github_name}
                </div>
                <div className="text-xs text-ash-500">
                  {r.last_synced_at ? `Last synced ${r.last_synced_at}` : "Never synced"}
                </div>
              </div>
              <button
                onClick={() => handleSync(r.id)}
                disabled={r.is_syncing || syncingId === r.id}
                className="flex items-center gap-1.5 rounded-lg border border-ink-600 px-3 py-1.5 text-xs text-ash-300 transition hover:border-trace hover:text-ash-100 disabled:opacity-40"
              >
                <RefreshCw size={12} className={syncingId === r.id ? "animate-spin" : ""} />
                {r.is_syncing || syncingId === r.id ? "Syncing..." : "Sync"}
              </button>
            </div>
          ))}
          {repos.length === 0 && !error && (
            <p className="text-sm text-ash-500">No repositories connected yet.</p>
          )}
        </div>
      </div>
    </main>
  );
}
