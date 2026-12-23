import Link from "next/link";
import { ArrowUpRight, GitBranch, Activity, ShieldAlert } from "lucide-react";

const EXAMPLE_TRACES = [
  { q: "Why is Redis used here instead of PostgreSQL?", w: "92%" },
  { q: "Who introduced this retry logic, and why?", w: "78%" },
  { q: "What breaks if I remove this service?", w: "65%" },
  { q: "Which deployment caused this latency spike?", w: "54%" },
];

const FEATURES = [
  {
    icon: GitBranch,
    title: "Git History Agent",
    body: "Reads commit messages and PR discussions to reconstruct the reasoning behind a change — not just the diff.",
  },
  {
    icon: Activity,
    title: "Retrieval Agent",
    body: "Hybrid vector + metadata search surfaces the exact commits and PRs relevant to your question, ranked and cited.",
  },
  {
    icon: ShieldAlert,
    title: "Synthesis Agent",
    body: "Combines specialist findings into one direct, cited answer — grounded in what actually happened, not a guess.",
  },
];

export default function LandingPage() {
  return (
    <main className="min-h-screen bg-ink-950">
      <nav className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <span className="font-display text-lg font-bold tracking-tight text-ash-100">
          Dev<span className="text-trace">Mind</span>
        </span>
        <Link
          href="/chat"
          className="rounded-full border border-ink-600 px-4 py-2 text-sm text-ash-300 transition hover:border-trace hover:text-ash-100"
        >
          Open chat
        </Link>
      </nav>

      <section className="grid-overlay bg-grid-fade">
        <div className="mx-auto max-w-6xl px-6 pb-24 pt-16 md:pt-24">
          <div className="mb-6 flex gap-1.5" aria-hidden>
            <div className="trace-bar w-10" style={{ animationDelay: "0ms" }} />
            <div className="trace-bar w-6 bg-signal" style={{ animationDelay: "120ms" }} />
            <div className="trace-bar w-16" style={{ animationDelay: "240ms" }} />
          </div>

          <h1 className="max-w-3xl font-display text-4xl font-bold leading-[1.1] tracking-tight text-ash-100 md:text-6xl">
            Every line of code has a reason.
            <br />
            <span className="text-trace">DevMind finds it.</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg text-ash-500">
            An engineering intelligence layer that traces code back through
            commits, pull requests, and production history — so your team
            stops guessing and starts knowing why.
          </p>
          <div className="mt-9 flex items-center gap-4">
            <Link
              href="/chat"
              className="inline-flex items-center gap-2 rounded-lg bg-trace px-5 py-3 font-medium text-ink-950 transition hover:bg-trace-bright"
            >
              Ask DevMind <ArrowUpRight size={16} />
            </Link>
            <span className="font-mono text-xs text-ash-500">
              connects to a real GitHub repo in under a minute
            </span>
          </div>

          {/* Signature element: trace waterfall demo */}
          <div className="mt-16 rounded-2xl border border-ink-700 bg-ink-900/60 p-6 backdrop-blur">
            <div className="mb-4 font-mono text-xs text-ash-500">
              query_trace.log
            </div>
            <div className="space-y-3">
              {EXAMPLE_TRACES.map((t, i) => (
                <div key={t.q} className="flex items-center gap-4">
                  <div
                    className="trace-bar"
                    style={{ width: t.w, animationDelay: `${i * 140}ms` }}
                  />
                  <span className="font-mono text-sm text-ash-300">{t.q}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="border-t border-ink-800 py-20">
        <div className="mx-auto max-w-6xl px-6">
          <h2 className="mb-12 font-display text-2xl font-bold text-ash-100">
            How an answer gets built
          </h2>
          <div className="grid gap-8 md:grid-cols-3">
            {FEATURES.map((f) => (
              <div key={f.title} className="rounded-xl border border-ink-700 bg-ink-900/40 p-6">
                <f.icon className="mb-4 text-trace" size={22} />
                <h3 className="mb-2 font-display text-lg font-bold text-ash-100">
                  {f.title}
                </h3>
                <p className="text-sm leading-relaxed text-ash-500">{f.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="border-t border-ink-800 py-10">
        <div className="mx-auto max-w-6xl px-6 font-mono text-xs text-ash-700">
          DevMind — Engineering Digital Twin
        </div>
      </footer>
    </main>
  );
}
