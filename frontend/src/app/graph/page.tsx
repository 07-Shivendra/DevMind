"use client";

import { useState } from "react";
import { Network, Search } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { AppNav } from "@/components/app-nav";
import { useRequireAuth } from "@/hooks/use-require-auth";

interface DependentService {
  service: string;
  hops: number;
}

interface RelatedIncident {
  incident_id: string;
  title: string;
}

interface ImpactResult {
  service_name: string;
  dependent_services: DependentService[];
  related_incidents: RelatedIncident[];
  risk_score: number;
}

function riskColor(score: number): string {
  if (score >= 0.7) return "text-red-400";
  if (score >= 0.4) return "text-trace";
  return "text-signal";
}

export default function GraphPage() {
  const authChecked = useRequireAuth();
  const [serviceName, setServiceName] = useState("");
  const [result, setResult] = useState<ImpactResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleAnalyze(e: React.FormEvent) {
    e.preventDefault();
    if (!serviceName.trim()) return;

    setLoading(true);
    setError(null);
    const res = await apiFetch("/api/v1/impact/analyze", {
      method: "POST",
      body: JSON.stringify({ service_name: serviceName, max_hops: 3 }),
    });
    setLoading(false);

    if (res.ok) {
      setResult(await res.json());
    } else {
      setError("Couldn't analyze that service — sign in and make sure trace/incident data has been ingested.");
    }
  }

  if (!authChecked) return null;

  return (
    <main className="min-h-screen bg-ink-950">
      <AppNav />
      <div className="mx-auto max-w-3xl px-6 py-10">
        <h1 className="mb-2 font-display text-2xl font-bold text-ash-100">Knowledge Graph</h1>
        <p className="mb-6 text-sm text-ash-500">
          Blast-radius / impact analysis — &quot;what breaks if I remove this service?&quot;
        </p>

        <form onSubmit={handleAnalyze} className="mb-8 flex gap-2">
          <input
            value={serviceName}
            onChange={(e) => setServiceName(e.target.value)}
            placeholder="Service name (e.g. PaymentService)"
            className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading}
            className="flex items-center gap-1 rounded-lg bg-trace px-4 py-2 text-sm font-medium text-ink-950 hover:bg-trace-bright disabled:opacity-50"
          >
            <Search size={14} /> {loading ? "Analyzing..." : "Analyze"}
          </button>
        </form>

        {error && <p className="mb-4 text-sm text-red-400">{error}</p>}

        {result && (
          <div className="space-y-6">
            <div className="rounded-xl border border-ink-700 bg-ink-900/40 p-6">
              <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Network className="text-trace" size={16} />
                  <span className="font-display font-bold text-ash-100">{result.service_name}</span>
                </div>
                <div className={`font-mono text-lg font-bold ${riskColor(result.risk_score)}`}>
                  {result.risk_score.toFixed(2)}
                </div>
              </div>

              {/* Signature element: blast-radius bars, widths driven by hop
                  distance — closer dependents (more likely to break first)
                  render as longer bars, echoing the trace-bar motif from
                  the landing page. */}
              {result.dependent_services.length === 0 ? (
                <p className="text-sm text-ash-500">
                  No dependents found in the graph — ingest trace spans for this service to populate this.
                </p>
              ) : (
                <div className="space-y-2">
                  {result.dependent_services
                    .sort((a, b) => a.hops - b.hops)
                    .map((d) => (
                      <div key={d.service} className="flex items-center gap-3">
                        <div
                          className="h-2 rounded-full bg-trace"
                          style={{ width: `${Math.max(20, 100 - d.hops * 25)}%` }}
                        />
                        <span className="font-mono text-sm text-ash-300">{d.service}</span>
                        <span className="ml-auto font-mono text-xs text-ash-700">{d.hops} hop(s)</span>
                      </div>
                    ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-ink-700 bg-ink-900/40 p-6">
              <h2 className="mb-3 font-display font-bold text-ash-100">Related incidents</h2>
              {result.related_incidents.length === 0 ? (
                <p className="text-sm text-ash-500">No incidents on record for this service.</p>
              ) : (
                <div className="space-y-2">
                  {result.related_incidents.map((i) => (
                    <div key={i.incident_id} className="font-mono text-sm text-ash-300">
                      {i.title}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
