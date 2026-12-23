"use client";

import { useState } from "react";
import { Activity, Search, ExternalLink } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { AppNav } from "@/components/app-nav";
import { useRequireAuth } from "@/hooks/use-require-auth";

interface ServiceMetric {
  service_name: string;
  metric_name: string;
  value: number;
}

interface GrafanaDashboard {
  uid: string;
  title: string;
  url: string;
  folder_title: string | null;
}

const METRIC_LABELS: Record<string, string> = {
  latency_p99_ms: "p99 latency (ms)",
  error_rate: "Error rate",
  throughput_rps: "Throughput (req/s)",
};

export default function ObservabilityPage() {
  const authChecked = useRequireAuth();
  const [serviceName, setServiceName] = useState("");
  const [metrics, setMetrics] = useState<ServiceMetric[]>([]);
  const [dashboards, setDashboards] = useState<GrafanaDashboard[]>([]);
  const [searched, setSearched] = useState(false);

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (!serviceName.trim()) return;

    const res = await apiFetch(`/api/v1/telemetry/metrics/${encodeURIComponent(serviceName)}`);
    setMetrics(res.ok ? await res.json() : []);
    setSearched(true);
  }

  async function loadDashboards() {
    const res = await apiFetch("/api/v1/telemetry/grafana/dashboards");
    if (res.ok) setDashboards(await res.json());
  }

  if (!authChecked) return null;

  return (
    <main className="min-h-screen bg-ink-950">
      <AppNav />
      <div className="mx-auto max-w-3xl px-6 py-10">
        <h1 className="mb-6 font-display text-2xl font-bold text-ash-100">Observability</h1>

        <form onSubmit={handleSearch} className="mb-8 flex gap-2">
          <input
            value={serviceName}
            onChange={(e) => setServiceName(e.target.value)}
            placeholder="Service name (e.g. OrderService)"
            className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ash-100 placeholder:text-ash-700 focus:border-trace focus:outline-none"
          />
          <button
            type="submit"
            className="flex items-center gap-1 rounded-lg bg-trace px-4 py-2 text-sm font-medium text-ink-950 hover:bg-trace-bright"
          >
            <Search size={14} /> Look up
          </button>
        </form>

        {searched && (
          <div className="mb-8 rounded-xl border border-ink-700 bg-ink-900/40 p-6">
            <div className="mb-4 flex items-center gap-2">
              <Activity size={16} className="text-trace" />
              <h2 className="font-display font-bold text-ash-100">Latest metrics</h2>
            </div>
            {metrics.length === 0 ? (
              <p className="text-sm text-ash-500">
                No metrics ingested for &quot;{serviceName}&quot; yet — call{" "}
                <code className="text-xs">POST /api/v1/telemetry/metrics/pull</code> once Prometheus is configured.
              </p>
            ) : (
              <div className="space-y-2">
                {metrics.map((m) => (
                  <div key={m.metric_name} className="flex items-center justify-between font-mono text-sm">
                    <span className="text-ash-300">{METRIC_LABELS[m.metric_name] || m.metric_name}</span>
                    <span className="text-trace">{m.value.toFixed(2)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="rounded-xl border border-ink-700 bg-ink-900/40 p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display font-bold text-ash-100">Grafana dashboards</h2>
            <button onClick={loadDashboards} className="text-xs text-trace hover:text-trace-bright">
              Refresh
            </button>
          </div>
          {dashboards.length === 0 ? (
            <p className="text-sm text-ash-500">
              None loaded — click Refresh, or run{" "}
              <code className="text-xs">POST /api/v1/telemetry/grafana/pull</code> once Grafana is configured.
            </p>
          ) : (
            <div className="space-y-2">
              {dashboards.map((d) => (
                <a
                  key={d.uid}
                  href={d.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center justify-between rounded-lg border border-ink-700 px-4 py-2 text-sm text-ash-300 hover:border-trace hover:text-ash-100"
                >
                  <span>{d.title}</span>
                  <ExternalLink size={14} />
                </a>
              ))}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
