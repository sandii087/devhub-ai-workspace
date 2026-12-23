import { useEffect, useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"

type Project = { id: number; name: string; description: string; workspace: string; status: "active" | "planning" | "archived" }

const SEED: Project[] = [
  { id: 1, name: "DevHub AI Platform", description: "Developer collaboration platform with AI agents.", workspace: "Demo Workspace", status: "active" },
  { id: 2, name: "Agent Evaluation Suite", description: "Harness for scoring AI agent outputs.", workspace: "Demo Workspace", status: "planning" },
  { id: 3, name: "Knowledge Base Search", description: "Local keyword search over built-in notes.", workspace: "Research", status: "active" },
]

const LS_KEY = "devhub_projects"

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [name, setName] = useState("")
  const [filter, setFilter] = useState<"all" | Project["status"]>("all")

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(LS_KEY)
      setProjects(raw ? JSON.parse(raw) : SEED)
    } catch {
      setProjects(SEED)
    }
  }, [])

  const persist = (next: Project[]) => {
    setProjects(next)
    window.localStorage.setItem(LS_KEY, JSON.stringify(next))
  }

  const add = (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    persist([
      { id: Date.now(), name: name.trim(), description: "", workspace: "Demo Workspace", status: "planning" },
      ...projects,
    ])
    setName("")
  }

  const shown = filter === "all" ? projects : projects.filter((p) => p.status === filter)

  return (
    <AppShell title="Projects" subtitle="Projects across workspaces (demo data cached in your browser).">
      <Card className="mb-6">
        <form onSubmit={add} className="flex flex-col sm:flex-row gap-3">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="New project name"
            className="flex-1 bg-background border border-input rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
          />
          <button className="px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90">
            Add project
          </button>
        </form>
      </Card>

      <div className="flex gap-2 mb-4">
        {(["all", "active", "planning", "archived"] as const).map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={
              "px-3 py-1.5 rounded-full text-xs font-medium border " +
              (filter === f ? "bg-primary text-primary-foreground border-primary" : "border-border text-muted-foreground hover:text-foreground")
            }
          >
            {f}
          </button>
        ))}
      </div>

      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {shown.map((p) => (
          <Card key={p.id} className="hover:border-accent transition-colors">
            <div className="flex items-start justify-between gap-2 mb-2">
              <h3 className="font-semibold">{p.name}</h3>
              <span className="text-[10px] uppercase tracking-wide px-2 py-0.5 rounded-full border border-border text-muted-foreground shrink-0">
                {p.status}
              </span>
            </div>
            <p className="text-sm text-muted-foreground mb-3 min-h-[2.5rem]">{p.description || "No description"}</p>
            <div className="text-xs text-muted-foreground">Workspace: {p.workspace}</div>
          </Card>
        ))}
        {shown.length === 0 && <p className="text-sm text-muted-foreground">No projects match this filter.</p>}
      </div>
    </AppShell>
  )
}
