import { AppShell, Card } from "../components/layout/AppShell"

const AGENTS = [
  { name: "Code Review", desc: "Flags bugs, style issues and risky patterns in diffs.", live: true, endpoint: "POST /api/agents/code-review/" },
  { name: "Debugging", desc: "Identifies root causes from stack traces and failing tests.", live: false },
  { name: "Testing & QA", desc: "Generates test cases and edge-case checklists.", live: false },
  { name: "Documentation", desc: "Writes function docs and README sections.", live: false },
  { name: "Project Planning", desc: "Breaks epics into tasks and milestones.", live: false },
  { name: "AI Evaluation", desc: "Scores agent outputs with pass/fail/needs-review verdicts.", live: true, endpoint: "POST /api/evaluations/" },
  { name: "Repository Analysis", desc: "Summarizes public repositories and pull requests.", live: false },
]

export default function AgentsPage() {
  return (
    <AppShell title="AI Agents" subtitle="Seven specialized agents. 'Live' means the deployed backend exposes it.">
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
