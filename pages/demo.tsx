import { useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"

/**
 * Recruiter demo: fully isolated synthetic data.
 * No backend calls, no credentials, no user data.
 */

const SYNTHETIC_FINDINGS = [
  { severity: "high", file: "api/queries.py", message: "SQL built by string concatenation allows injection." },
  { severity: "medium", file: "auth/session.py", message: "Session token never expires; add TTL." },
  { severity: "low", file: "utils/format.py", message: "Unused import 'os'." },
]

const SYNTHETIC_TASKS = [
  { id: 1, title: "Parameterize SQL queries", status: "todo" },
  { id: 2, title: "Add session TTL", status: "in_progress" },
  { id: 3, title: "Remove unused imports", status: "done" },
]

export default function DemoPage() {
  const [ranReview, setRanReview] = useState(false)
  const [ranEval, setRanEval] = useState(false)

  return (
    <AppShell
      title="Recruiter Demo"
      subtitle="Interactive walkthrough with isolated synthetic data. Nothing here touches real users, code or credentials."
    >
      <div className="grid lg:grid-cols-2 gap-6">
        <Card>
          <h2 className="font-semibold mb-1">1 · AI Code Review</h2>
          <p className="text-sm text-muted-foreground mb-4">
            A sample diff is reviewed by the code-review agent. Findings shown are pre-computed synthetic output.
          </p>
          <pre className="bg-background border border-border rounded-lg p-3 text-xs overflow-x-auto mb-4">{`- cursor.execute("SELECT * FROM users WHERE id = " + user_id)
+ cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))`}</pre>
          <button
            onClick={() => setRanReview(true)}
            className="px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90"
          >
            {ranReview ? "Re-run review" : "Run review"}
          </button>
          {ranReview && (
            <ul className="mt-4 space-y-2">
              {SYNTHETIC_FINDINGS.map((f) => (
                <li key={f.message} className="text-sm bg-background border border-border rounded-lg p-3">
                  <span
                    className={
                      "text-[10px] uppercase px-2 py-0.5 rounded-full border mr-2 " +
                      (f.severity === "high"
                        ? "text-red-400 border-red-400/40"
                        : f.severity === "medium"
                        ? "text-yellow-400 border-yellow-400/40"
                        : "text-muted-foreground border-border")
                    }
                  >
                    {f.severity}
                  </span>
                  <code className="text-xs text-accent">{f.file}</code>
                  <div className="mt-1 text-muted-foreground">{f.message}</div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="font-semibold mb-1">2 · Evaluation Lab</h2>
          <p className="text-sm text-muted-foreground mb-4">
            Score the review above with the evaluation agent. Verdict is synthetic.
          </p>
          <button
            onClick={() => setRanEval(true)}
            className="px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90"
          >
            Evaluate output
          </button>
          {ranEval && (
            <div className="mt-4 bg-background border border-border rounded-lg p-4 text-sm">
              <div className="flex items-center justify-between mb-2">
                <span className="font-medium">Verdict</span>
                <span className="text-emerald-400 border border-emerald-400/40 rounded-full px-2 py-0.5 text-xs">pass</span>
              </div>
              <p className="text-muted-foreground">
                Findings are specific, actionable and correctly prioritized. Score: 0.86.
              </p>
            </div>
          )}
        </Card>

        <Card className="lg:col-span-2">
          <h2 className="font-semibold mb-1">3 · Kanban from findings</h2>
          <p className="text-sm text-muted-foreground mb-4">
            Findings become tasks. Read-only walkthrough of the board interaction.
          </p>
          <div className="grid sm:grid-cols-3 gap-3">
            {(["todo", "in_progress", "done"] as const).map((status) => (
              <div key={status} className="bg-background border border-border rounded-lg p-3">
                <div className="text-xs uppercase tracking-wide text-muted-foreground mb-2">{status.replace("_", " ")}</div>
                <div className="space-y-2">
                  {SYNTHETIC_TASKS.filter((t) => t.status === status).map((t) => (
                    <div key={t.id} className="text-sm bg-card border border-border rounded-md p-2">
                      {t.title}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <p className="text-xs text-muted-foreground mt-6">
        Demo data is synthetic and isolated in this page. Sign in on the live app to use the real backend.
      </p>
    </AppShell>
  )
}
