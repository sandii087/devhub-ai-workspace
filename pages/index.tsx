import Link from "next/link"
import { useEffect, useState } from "react"
import { AppShell, Card, Stat } from "../components/layout/AppShell"
import { API_HOST, backendHealth } from "../lib/api"

const FEATURES = [
  { href: "/workspaces", title: "Workspaces", desc: "Organize work with permission-based access.", cta: "Manage workspaces" },
  { href: "/projects", title: "Projects", desc: "Track projects and their tasks per workspace.", cta: "View projects" },
  { href: "/project-board", title: "Kanban Board", desc: "Drag tasks across todo, in progress and done.", cta: "Open board" },
  { href: "/ai-chat", title: "Code Review Assistant", desc: "Run deterministic, rule-based code review via the signed-in DevHub API.", cta: "Open reviewer" },
  { href: "/agents", title: "Agent Tools", desc: "Two rule-based endpoints are live; the other agent scaffolds are not exposed yet.", cta: "Inspect agents" },
  { href: "/evaluation", title: "Evaluation Lab", desc: "Record heuristic pass / fail / needs-review verdicts for submitted output.", cta: "Open lab" },
  { href: "/knowledge", title: "Knowledge Base", desc: "Local keyword search over a few built-in notes in the browser.", cta: "Browse notes" },
  { href: "/repos", title: "Repository Intelligence", desc: "Look up live metadata for public GitHub repositories.", cta: "Look up a repo" },
]

export default function Dashboard() {
  const [health, setHealth] = useState<"checking" | "online" | "offline">("checking")

  useEffect(() => {
    backendHealth()
      .then(() => setHealth("online"))
      .catch(() => setHealth("offline"))
  }, [])

  return (
    <AppShell title="Dashboard" subtitle="Developer collaboration workspace with deterministic agent tools.">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <Stat label="Backend API" value={health === "online" ? "Live" : health === "offline" ? "Down" : "…"} hint={API_HOST} />
        <Stat label="Agent endpoints" value="2 live" hint="Rule-based code review + evaluation" />
        <Stat label="LLM integration" value="Planned" hint="Separate milestone" />
        <Stat label="Auth" value="JWT" hint="Role-based access" />
      </div>

      <h2 className="text-lg font-semibold mb-4">Platform</h2>
      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {FEATURES.map((f) => (
          <Card key={f.href} className="hover:border-accent transition-colors flex flex-col">
            <h3 className="font-semibold mb-1">{f.title}</h3>
            <p className="text-sm text-muted-foreground mb-4 flex-1">{f.desc}</p>
            <Link href={f.href} className="text-sm text-accent hover:underline">
              {f.cta} →
            </Link>
          </Card>
        ))}
      </div>

      <div className="mt-8">
        <Card className="border-dashed">
          <h3 className="font-semibold mb-1">Recruiter?</h3>
          <p className="text-sm text-muted-foreground mb-3">
            Try the interactive demo with isolated synthetic data. No sign-in required.
          </p>
          <Link href="/demo" className="inline-block text-sm px-4 py-2 rounded-md bg-primary text-primary-foreground hover:opacity-90">
            Open recruiter demo
          </Link>
        </Card>
      </div>
    </AppShell>
  )
}
