import { useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"

type RepoInfo = { full_name: string; description: string | null; stars: number; forks: number; language: string | null; open_issues: number; html_url: string }

export default function ReposPage() {
  const [repo, setRepo] = useState("sandii087/devhub-ai-workspace")
  const [info, setInfo] = useState<RepoInfo | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const analyze = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setInfo(null)
    try {
      const res = await fetch(`https://api.github.com/repos/${repo.trim()}`, {
        headers: { Accept: "application/vnd.github+json" },
      })
      if (!res.ok) throw new Error(res.status === 404 ? "Repository not found (or private)" : `GitHub API ${res.status}`)
      const j = await res.json()
      setInfo({
        full_name: j.full_name,
        description: j.description,
        stars: j.stargazers_count,
        forks: j.forks_count,
        language: j.language,
        open_issues: j.open_issues_count,
        html_url: j.html_url,
      })
    } catch (err: any) {
      setError(err?.message || "Failed to analyze repository")
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell title="Repository Intelligence" subtitle="Live metadata analysis of public GitHub repositories via the GitHub API.">
      <Card className="mb-6">
        <form onSubmit={analyze} className="flex flex-col sm:flex-row gap-3">
          <input
            value={repo}
            onChange={(e) => setRepo(e.target.value)}
            placeholder="owner/repo"
            className="flex-1 bg-background border border-input rounded-md px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-ring"
          />
          <button
            disabled={busy}
            className="px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90 disabled:opacity-50"
          >
            {busy ? "Analyzing…" : "Analyze"}
          </button>
        </form>
        {error && <p className="text-xs text-red-400 mt-3">{error}</p>}
      </Card>

      {info && (
        <Card>
          <div className="flex items-center justify-between gap-4 mb-3">
            <h2 className="font-semibold">{info.full_name}</h2>
            <a href={info.html_url} target="_blank" rel="noreferrer" className="text-xs text-accent hover:underline">
              Open on GitHub →
            </a>
          </div>
          <p className="text-sm text-muted-foreground mb-4">{info.description || "No description"}</p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
            {[
              ["Stars", info.stars],
              ["Forks", info.forks],
              ["Open issues", info.open_issues],
              ["Language", info.language || "—"],
            ].map(([k, v]) => (
              <div key={String(k)} className="bg-background border border-border rounded-lg p-3">
                <div className="text-lg font-bold text-accent">{v}</div>
                <div className="text-xs text-muted-foreground">{k}</div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </AppShell>
  )
}
