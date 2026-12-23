"use client";

import { useEffect, useState } from "react";
import { GitCommit, GitPullRequest, FileText, AlertTriangle, FolderGit2, Rocket, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { AppNav } from "@/components/app-nav";
import { useRequireAuth } from "@/hooks/use-require-auth";

interface HighRiskService {
  service_name: string;
  dependent_count: number;
  incident_count: number;
  risk_score: number;
}

interface Summary {
  repository_count: number;
  commit_count: number;
  pull_request_count: number;
  incident_count: number;
  incidents_by_severity: Record<string, number>;
  document_count: number;
  deployment_count: number;
  deployment_frequency_per_week: number;
  deployment_failure_rate: number;
  high_risk_services: HighRiskService[];
}

const SEVERITY_COLOR: Record<string, string> = {
  sev1: "text-red-400",
  sev2: "text-trace",
  sev3: "text-signal",
  sev4: "text-ash-500",
};

export default function DashboardPage() {
  const authChecked = useRequireAuth();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authChecked) return;
    apiFetch("/api/v1/dashboard/summary")
      .then(async (res) => {
        if (!res.ok) throw new Error(`${res.status}`);
        setSummary(await res.json());
      })
      .catch(() => setError("Couldn't load dashboard data. Sign in and connect a repository first."));
  }, [authChecked]);

  const cards = summary
    ? [
        { label: "Repositories", value: summary.repository_count, icon: FolderGit2 },
        { label: "Commits indexed", value: summary.commit_count, icon: GitCommit },
        { label: "Pull requests indexed", value: summary.pull_request_count, icon: GitPullRequest },
        { label: "Documents indexed", value: summary.document_count, icon: FileText },
        { label: "Deploys / week", value: summary.deployment_frequency_per_week, icon: Rocket },
        {
          label: "Deploy failure rate",
          value: `${Math.round(summary.deployment_failure_rate * 100)}%`,
          icon: Rocket,
        },
      ]
    : [];

  if (!authChecked) return null;

  return (
    <main className="min-h-screen bg-ink-950">
      <AppNav />
      <div className="mx-auto max-w-6xl px-6 py-10">
        <h1 className="mb-8 font-display text-2xl font-bold text-ash-100">
          Repository health
        </h1>

        {error && <p className="text-sm text-ash-500">{error}</p>}

        {summary && (
          <>
            <div className="mb-10 grid grid-cols-2 gap-4 md:grid-cols-4">
              {cards.map((c) => (
                <div key={c.label} className="rounded-xl border border-ink-700 bg-ink-900/40 p-5">
                  <c.icon className="mb-3 text-trace" size={18} />
                  <div className="font-display text-2xl font-bold text-ash-100">{c.value}</div>
                  <div className="text-xs text-ash-500">{c.label}</div>
                </div>
              ))}
            </div>

            <div className="mb-6 rounded-xl border border-ink-700 bg-ink-900/40 p-6">
              <div className="mb-4 flex items-center gap-2">
                <AlertTriangle className="text-trace" size={16} />
                <h2 className="font-display font-bold text-ash-100">
                  Incidents ({summary.incident_count})
                </h2>
              </div>
              {summary.incident_count === 0 ? (
                <p className="text-sm text-ash-500">No incidents ingested yet.</p>
              ) : (
                <div className="space-y-2">
                  {Object.entries(summary.incidents_by_severity).map(([sev, count]) => (
                    <div key={sev} className="flex items-center justify-between font-mono text-sm">
                      <span className={SEVERITY_COLOR[sev] || "text-ash-300"}>{sev.toUpperCase()}</span>
                      <span className="text-ash-500">{count}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-ink-700 bg-ink-900/40 p-6">
              <div className="mb-4 flex items-center gap-2">
                <ShieldAlert className="text-trace" size={16} />
                <h2 className="font-display font-bold text-ash-100">High-risk services</h2>
              </div>
              {summary.high_risk_services.length === 0 ? (
                <p className="text-sm text-ash-500">
                  No service graph data yet — ingest trace spans or incidents to populate this.
                </p>
              ) : (
                <div className="space-y-3">
                  {summary.high_risk_services.map((s) => (
                    <div key={s.service_name} className="flex items-center justify-between">
                      <div>
                        <div className="font-mono text-sm text-ash-100">{s.service_name}</div>
                        <div className="text-xs text-ash-500">
                          {s.dependent_count} dependent(s) · {s.incident_count} incident(s)
                        </div>
                      </div>
                      <div className="font-mono text-sm text-trace">{s.risk_score.toFixed(2)}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </main>
  );
}
