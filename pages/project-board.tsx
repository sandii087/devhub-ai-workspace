import { useEffect, useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"

type Status = "todo" | "in_progress" | "done"
type Task = { id: string; title: string; status: Status; priority: "low" | "medium" | "high" }

const COLUMNS: { id: Status; title: string }[] = [
  { id: "todo", title: "To do" },
  { id: "in_progress", title: "In progress" },
  { id: "done", title: "Done" },
]

const SEED: Task[] = [
  { id: "t1", title: "Wire code review agent endpoint", status: "in_progress", priority: "high" },
  { id: "t2", title: "Fix Tailwind/PostCSS pipeline", status: "done", priority: "high" },
  { id: "t3", title: "Add evaluation lab UI", status: "todo", priority: "medium" },
  { id: "t4", title: "Document knowledge search", status: "todo", priority: "low" },
]

const LS_KEY = "devhub_tasks"

export default function ProjectBoard() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [title, setTitle] = useState("")
  const [dragId, setDragId] = useState<string | null>(null)

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(LS_KEY)
      setTasks(raw ? JSON.parse(raw) : SEED)
    } catch {
      setTasks(SEED)
    }
  }, [])

  const persist = (next: Task[]) => {
    setTasks(next)
    window.localStorage.setItem(LS_KEY, JSON.stringify(next))
  }

  const add = (e: React.FormEvent) => {
    e.preventDefault()
    if (!title.trim()) return
    persist([...tasks, { id: `t${Date.now()}`, title: title.trim(), status: "todo", priority: "medium" }])
    setTitle("")
  }

  const drop = (status: Status) => {
    if (!dragId) return
    persist(tasks.map((t) => (t.id === dragId ? { ...t, status } : t)))
    setDragId(null)
  }

  const priorityColor = (p: Task["priority"]) =>
    p === "high" ? "text-red-400 border-red-400/40" : p === "medium" ? "text-yellow-400 border-yellow-400/40" : "text-muted-foreground border-border"

  return (
    <AppShell title="Kanban Board" subtitle="Drag tasks between columns. State is saved in your browser.">
      <Card className="mb-6">
        <form onSubmit={add} className="flex flex-col sm:flex-row gap-3">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="New task title"
            className="flex-1 bg-background border border-input rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
          />
          <button className="px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90">
            Add task
          </button>
        </form>
      </Card>

      <div className="grid md:grid-cols-3 gap-4">
        {COLUMNS.map((col) => (
          <div
            key={col.id}
            onDragOver={(e) => e.preventDefault()}
            onDrop={() => drop(col.id)}
            className="bg-card border border-border rounded-xl p-3 min-h-[320px]"
          >
            <div className="flex items-center justify-between mb-3 px-1">
              <h3 className="font-semibold text-sm">{col.title}</h3>
              <span className="text-xs text-muted-foreground">{tasks.filter((t) => t.status === col.id).length}</span>
            </div>
            <div className="space-y-2">
              {tasks
                .filter((t) => t.status === col.id)
                .map((t) => (
                  <div
                    key={t.id}
                    draggable
                    onDragStart={() => setDragId(t.id)}
                    className="bg-background border border-border rounded-lg p-3 cursor-grab active:cursor-grabbing hover:border-accent transition-colors"
                  >
                    <div className="text-sm font-medium mb-2">{t.title}</div>
                    <span className={"text-[10px] uppercase px-2 py-0.5 rounded-full border " + priorityColor(t.priority)}>
                      {t.priority}
                    </span>
                  </div>
                ))}
            </div>
          </div>
        ))}
      </div>
    </AppShell>
  )
}
