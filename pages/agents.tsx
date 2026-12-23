import { AppShell, Card } from "../components/layout/AppShell"

const AGENTS = [
  { name: "Code Review", desc: "Deterministic static checks for common bugs, style issues and risky patterns.", live: true, endpoint: "POST /api/agents/code-review/" },
  { name: "Debugging", desc: "Scaffold that patterns-matches stack traces and failing tests in code.", live: false },
  { name: "Testing & QA", desc: "Scaffold that generates test-case and edge-case checklists in code.", live: false },
  { name: "Documentation", desc: "Scaffold that extracts function docs in code.", live: false },
  { name: "Project Planning", desc: "Scaffold that breaks goals into tasks and milestones in code.", live: false },
  { name: "AI Evaluation", desc: "Heuristic (non-LLM) scoring with pass/fail/needs-review verdicts.", live: true, endpoint: "POST /api/evaluations/" },
  { name: "Repository Analysis", desc: "Scaffold for local repository metadata extraction in code.", live: false },
]

export default function AgentsPage() {
  return (
    <AppShell
      title="Agent Tools"
      subtitle="Live endpoints are deterministic, rule-based implementations. No LLM provider is configured yet; LLM-backed agents are a separate milestone."
    >
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {AGENTS.map((a) => (
          <Card key={a.name} className="flex flex-col">
            <div className="flex items-center justify-between mb-2">
              <h3 className="font-semibold">{a.name}</h3>
              <span
                className={
                  "text-[10px] uppercase tracking-wide px-2 py-0.5 rounded-full border " +
                  (a.live ? "text-emerald-400 border-emerald-400/40" : "text-muted-foreground border-border")
                }
              >
                {a.live ? "live" : "in code"}
              </span>
            </div>
            <p className="text-sm text-muted-foreground flex-1">{a.desc}</p>
            {a.endpoint && <code className="mt-3 text-xs text-accent">{a.endpoint}</code>}
          </Card>
        ))}
      </div>
    </AppShell>
  )
}
