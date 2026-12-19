import Link from "next/link"
import { useEffect, useState } from "react"
import { AppShell, Card, Stat } from "../components/layout/AppShell"
import { backendHealth } from "../lib/api"

const FEATURES = [
  { href: "/workspaces", title: "Workspaces", desc: "Organize work with permission-based access.", cta: "Manage workspaces" },
  { href: "/projects", title: "Projects", desc: "Track projects and their tasks per workspace.", cta: "View projects" },
  { href: "/project-board", title: "Kanban Board", desc: "Drag tasks across todo, in progress and done.", cta: "Open board" },
  { href: "/ai-chat", title: "AI Assistant", desc: "Code review through the live DevHub agents API.", cta: "Chat with AI" },
  { href: "/agents", title: "AI Agents", desc: "Code review, debugging, QA, docs, planning, evaluation.", cta: "Inspect agents" },
  { href: "/evaluation", title: "Evaluation Lab", desc: "Score agent outputs with pass / fail verdicts.", cta: "Open lab" },
  { href: "/knowledge", title: "Knowledge Base", desc: "Grounded answers over your documents (RAG).", cta: "Browse knowledge" },
  { href: "/repos", title: "Repository Intelligence", desc: "Analyze public repositories and pull requests.", cta: "Analyze repos" },
]

export default function Dashboard() {
  const [health, setHealth] = useState<"checking" | "online" | "offline">("checking")

  useEffect(() => {
    backendHealth()
      .then(() => setHealth("online"))
      .catch(() => setHealth("offline"))
  }, [])

  return (
    <AppShell title="Dashboard" subtitle="AI-powered developer collaboration workspace.">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <Stat label="Backend API" value={health === "online" ? "Live" : health === "offline" ? "Down" : "…"} hint="devhub-ai-workspace.onrender.com" />
        <Stat label="AI models" value="25+" hint="Gemini free tier" />
        <Stat label="AI agents" value="7" hint="Code review, debug, QA, docs, planning, eval, repo" />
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
