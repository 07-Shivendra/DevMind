"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2, Copy, Check } from "lucide-react";
import { apiFetch, getCurrentUser, type CurrentUser } from "@/lib/api";
import { AppNav } from "@/components/app-nav";
import { useRequireAuth } from "@/hooks/use-require-auth";

interface ApiKey {
  id: string;
  name: string;
  is_active: boolean;
}

export default function SettingsPage() {
  const authChecked = useRequireAuth();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [newKeyName, setNewKeyName] = useState("");
  const [newlyCreatedKey, setNewlyCreatedKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadKeys() {
    const res = await apiFetch("/api/v1/api-keys");
    if (res.ok) setKeys(await res.json());
  }

  useEffect(() => {
    if (!authChecked) return;
    getCurrentUser().then(setUser);
    loadKeys();
  }, [authChecked]);

  const canManageKeys = user?.role === "owner" || user?.role === "admin";

  async function handleCreateKey(e: React.FormEvent) {
    e.preventDefault();
    if (!newKeyName.trim()) return;

    const res = await apiFetch("/api/v1/api-keys", {
      method: "POST",
      body: JSON.stringify({ name: newKeyName }),
    });
    if (res.ok) {
      const data = await res.json();
      setNewlyCreatedKey(data.api_key);
      setNewKeyName("");
      await loadKeys();
    } else {
      setError("Couldn't create API key — owner/admin role required.");
    }
  }

  async function handleRevoke(id: string) {
    await apiFetch(`/api/v1/api-keys/${id}`, { method: "DELETE" });
    await loadKeys();
  }

  function copyKey() {
    if (!newlyCreatedKey) return;
    navigator.clipboard.writeText(newlyCreatedKey);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  if (!authChecked) return null;

  return (
    <main className="min-h-screen bg-ink-950">
      <AppNav />
      <div className="mx-auto max-w-3xl px-6 py-10">
        <h1 className="mb-6 font-display text-2xl font-bold text-ash-100">Settings</h1>

        {user && (
          <div className="mb-8 rounded-xl border border-ink-700 bg-ink-900/40 p-6">
            <h2 className="mb-3 font-display font-bold text-ash-100">Account</h2>
            <div className="space-y-1 font-mono text-sm text-ash-300">
              <div>{user.email}</div>
              <div className="text-ash-500">Role: {user.role}</div>
            </div>
          </div>
        )}

        <div className="rounded-xl border border-ink-700 bg-ink-900/40 p-6">
          <h2 className="mb-1 font-display font-bold text-ash-100">API Keys</h2>
          <p className="mb-4 text-xs text-ash-500">
            Used for service-to-service calls: the scheduler, PagerDuty/Jira webhooks, Slack slash command.
          </p>

          {!canManageKeys ? (
            <p className="text-sm text-ash-500">Only owners/admins can manage API keys.</p>
          ) : (
            <>
              {newlyCreatedKey && (
                <div className="mb-4 rounded-lg border border-trace/40 bg-trace/10 p-4">
                  <p className="mb-2 text-xs text-trace">
                    Copy this now — it won&apos;t be shown again.
                  </p>
                  <div className="flex items-center gap-2">
                    <code className="flex-1 overflow-x-auto rounded bg-ink-950 px-3 py-2 font-mono text-xs text-ash-100">
                      {newlyCreatedKey}
                    </code>
                    <button
                      onClick={copyKey}
                      className="rounded-lg border border-ink-600 p-2 text-ash-300 hover:text-ash-100"
                    >
                      {copied ? <Check size={14} /> : <Copy size={14} />}
                    </button>
                  </div>
                </div>
              )}

              <form onSubmit={handleCreateKey} className="mb-4 flex gap-2">
                <input
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  placeholder="e.g. pagerduty-webhook"
                  className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
                />
                <button
                  type="submit"
                  className="flex items-center gap-1 rounded-lg bg-trace px-4 py-2 text-sm font-medium text-ink-950 hover:bg-trace-bright"
                >
                  <Plus size={14} /> Create
                </button>
              </form>

              {error && <p className="mb-4 text-sm text-red-400">{error}</p>}

              <div className="space-y-2">
                {keys.map((k) => (
                  <div
                    key={k.id}
                    className="flex items-center justify-between rounded-lg border border-ink-700 px-4 py-2"
                  >
                    <span className="font-mono text-sm text-ash-100">{k.name}</span>
                    <button
                      onClick={() => handleRevoke(k.id)}
                      className="text-ash-500 hover:text-red-400"
                      title="Revoke"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))}
                {keys.length === 0 && <p className="text-sm text-ash-500">No API keys yet.</p>}
              </div>
            </>
          )}
        </div>
      </div>
    </main>
  );
}
