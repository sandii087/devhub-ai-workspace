import { useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"
import { api } from "../lib/api"

type EvalRow = { id: string; agent: string; verdict: "pass" | "fail" | "needs_review"; score: number; note: string }

const SAMPLE_OUTPUT = `{
  "findings": [
    { "severity": "high", "message": "SQL built by string concatenation" }
  ]
}`

export default function EvaluationPage() {
  const [agent, setAgent] = useState("code-review")
  const [output, setOutput] = useState(SAMPLE_OUTPUT)
  const [rows, setRows] = useState<EvalRow[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const res = await api<any>("/api/evaluations/", {
        method: "POST",
        body: JSON.stringify({ agent_name: agent, output }),
      })
      const verdict: EvalRow["verdict"] = res.verdict || "needs_review"
      setRows((r) => [
        {
          id: `${Date.now()}`,
          agent,
          verdict,
          score: typeof res.score === "number" ? res.score : 0,
          note: res.message || res.note || "Recorded",
        },
        ...r,
      ])
    } catch (err: any) {
      setError(err?.message || "Evaluation failed")
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell title="Evaluation Lab" subtitle="Score submitted output with deterministic heuristics and record the verdict. No LLM judge is configured yet.">
      <div className="grid lg:grid-cols-2 gap-6">
        <Card>
          <h2 className="font-semibold mb-3">New evaluation</h2>
          <form onSubmit={run} className="space-y-3">
            <div>
              <label className="block text-sm mb-1">Agent</label>
              <select
                value={agent}
                onChange={(e) => setAgent(e.target.value)}
                className="w-full bg-background border border-input rounded-md px-3 py-2 text-sm"
              >
                {["code-review", "debugging", "testing-qa", "documentation", "project-planning", "repo-analysis"].map((a) => (
                  <option key={a}>{a}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-sm mb-1">Agent output (JSON or text)</label>
              <textarea
                value={output}
                onChange={(e) => setOutput(e.target.value)}
                rows={8}
                className="w-full bg-background border border-input rounded-md px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            {error && <p className="text-xs text-red-400 break-words">{error}</p>}
            <button
              disabled={busy}
              className="px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90 disabled:opacity-50"
            >
              {busy ? "Evaluating…" : "Run evaluation"}
            </button>
          </form>
        </Card>

        <Card>
          <h2 className="font-semibold mb-3">Results</h2>
          {rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">No evaluations recorded in this session yet.</p>
          ) : (
            <ul className="divide-y divide-border">
              {rows.map((r) => (
                <li key={r.id} className="py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium truncate">{r.agent}</div>
                    <div className="text-xs text-muted-foreground truncate">{r.note}</div>
                  </div>
                  <span
                    className={
                      "text-xs px-2 py-0.5 rounded-full border shrink-0 " +
                      (r.verdict === "pass"
                        ? "text-emerald-400 border-emerald-400/40"
                        : r.verdict === "fail"
                        ? "text-red-400 border-red-400/40"
                        : "text-yellow-400 border-yellow-400/40")
                    }
                  >
                    {r.verdict}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </AppShell>
  )
}
