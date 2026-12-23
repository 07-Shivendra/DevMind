"use client";

import { useEffect, useState } from "react";
import { Shield } from "lucide-react";
import { apiFetch, getCurrentUser, type CurrentUser } from "@/lib/api";
import { AppNav } from "@/components/app-nav";
import { useRequireAuth } from "@/hooks/use-require-auth";

interface AuditLogEntry {
  id: string;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export default function AdminPage() {
  const authChecked = useRequireAuth();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [forbidden, setForbidden] = useState(false);

  useEffect(() => {
    if (!authChecked) return;
    getCurrentUser().then(setUser);

    apiFetch("/api/v1/admin/audit-logs").then(async (res) => {
      if (res.status === 403) {
        setForbidden(true);
      } else if (res.ok) {
        setLogs(await res.json());
      }
    });
  }, [authChecked]);

  if (!authChecked) return null;

  return (
    <main className="min-h-screen bg-ink-950">
      <AppNav />
      <div className="mx-auto max-w-4xl px-6 py-10">
        <div className="mb-6 flex items-center gap-2">
          <Shield className="text-trace" size={20} />
          <h1 className="font-display text-2xl font-bold text-ash-100">Admin Panel</h1>
        </div>

        {forbidden ? (
          <p className="text-sm text-ash-500">Only owners/admins can view the audit log.</p>
        ) : (
          <div className="rounded-xl border border-ink-700 bg-ink-900/40 p-6">
            <h2 className="mb-4 font-display font-bold text-ash-100">Audit log</h2>
            {logs.length === 0 ? (
              <p className="text-sm text-ash-500">No activity recorded yet.</p>
            ) : (
              <div className="space-y-1">
                {logs.map((log) => (
                  <div
                    key={log.id}
                    className="grid grid-cols-[140px_1fr_auto] items-center gap-3 border-b border-ink-800 py-2 font-mono text-xs last:border-0"
                  >
                    <span className="text-ash-700">{new Date(log.created_at).toLocaleString()}</span>
                    <span className="text-ash-300">
                      {log.action}
                      {log.resource_type && <span className="text-ash-700"> · {log.resource_type}</span>}
                    </span>
                    <span className="text-ash-500">{log.resource_id?.slice(0, 8) || ""}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </main>
  );
}
