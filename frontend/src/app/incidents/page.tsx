"use client";

import { useEffect, useState } from "react";
import { Plus, AlertTriangle } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { AppNav } from "@/components/app-nav";
import { useRequireAuth } from "@/hooks/use-require-auth";

interface Incident {
  id: string;
  title: string;
  severity: string;
  affected_services: string[] | null;
}

const SEVERITY_COLOR: Record<string, string> = {
  sev1: "border-red-500/40 text-red-400",
  sev2: "border-trace/40 text-trace",
  sev3: "border-signal/40 text-signal",
  sev4: "border-ash-500/40 text-ash-500",
};

export default function IncidentsPage() {
  const authChecked = useRequireAuth();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [severity, setSeverity] = useState("sev3");
  const [services, setServices] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function loadIncidents() {
    const res = await apiFetch("/api/v1/incidents");
    if (res.ok) setIncidents(await res.json());
  }

  useEffect(() => {
    if (!authChecked) return;
    loadIncidents();
  }, [authChecked]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim() || !summary.trim()) return;

    const res = await apiFetch("/api/v1/incidents", {
      method: "POST",
      body: JSON.stringify({
        title,
        summary,
        severity,
        affected_services: services.split(",").map((s) => s.trim()).filter(Boolean),
        occurred_at: new Date().toISOString(),
      }),
    });

    if (res.ok) {
      const created = await res.json();
      setIncidents((prev) => [created, ...prev]);
      setTitle("");
      setSummary("");
      setServices("");
      setShowForm(false);
    } else {
      setError("Couldn't create incident.");
    }
  }

  if (!authChecked) return null;

  return (
    <main className="min-h-screen bg-ink-950">
      <AppNav />
      <div className="mx-auto max-w-3xl px-6 py-10">
        <div className="mb-6 flex items-center justify-between">
          <h1 className="font-display text-2xl font-bold text-ash-100">Incidents</h1>
          <button
            onClick={() => setShowForm(!showForm)}
            className="flex items-center gap-1 rounded-lg bg-trace px-4 py-2 text-sm font-medium text-ink-950 hover:bg-trace-bright"
          >
            <Plus size={14} /> Log incident
          </button>
        </div>

        <p className="mb-6 text-sm text-ash-500">
          Incidents also arrive automatically via the PagerDuty and Jira webhooks (see the Deployment
          Guide for webhook setup). Logging one here links it into the knowledge graph immediately.
        </p>

        {showForm && (
          <form onSubmit={handleCreate} className="mb-6 space-y-3 rounded-xl border border-ink-700 bg-ink-900/40 p-6">
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Incident title"
              className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
            />
            <textarea
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="What happened?"
              rows={3}
              className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
            />
            <div className="flex gap-3">
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value)}
                className="rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 focus:border-trace focus:outline-none"
              >
                <option value="sev1">SEV1</option>
                <option value="sev2">SEV2</option>
                <option value="sev3">SEV3</option>
                <option value="sev4">SEV4</option>
              </select>
              <input
                value={services}
                onChange={(e) => setServices(e.target.value)}
                placeholder="Affected services (comma-separated)"
                className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="rounded-lg bg-trace px-4 py-2 text-sm font-medium text-ink-950 hover:bg-trace-bright"
            >
              Log incident
            </button>
          </form>
        )}

        {error && <p className="mb-4 text-sm text-red-400">{error}</p>}

        <div className="space-y-2">
          {incidents.map((i) => (
            <div key={i.id} className={`rounded-lg border p-4 ${SEVERITY_COLOR[i.severity] || "border-ink-700"}`}>
              <div className="flex items-center gap-2">
                <AlertTriangle size={14} />
                <span className="font-mono text-sm text-ash-100">{i.title}</span>
                <span className="ml-auto font-mono text-xs uppercase">{i.severity}</span>
              </div>
              {i.affected_services && i.affected_services.length > 0 && (
                <p className="mt-1 text-xs text-ash-500">{i.affected_services.join(", ")}</p>
              )}
            </div>
          ))}
          {incidents.length === 0 && (
            <p className="text-sm text-ash-500">No incidents logged yet.</p>
          )}
        </div>
      </div>
    </main>
  );
}
