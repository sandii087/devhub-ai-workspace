import type { ReactNode } from "react"
import { useState, useEffect } from "react"
import { useForm } from "react-hook-form"
import { useRouter } from "next/router"

export default function ProjectBoardPage() {
  const router = useRouter()
  const { register } = useForm()
  const projectId = router.query.id as string
  const [tasks, setTasks] = useState([])
  const [loading, setLoading] = useState(true)
  const [newTaskTitle, setNewTaskTitle] = useState("")

  useEffect(() => {
    fetch(`/api/projects/${projectId}`, {
      headers: {
        Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
      },
    })
      .then((r) => r.json())
      .then((pr) => {
        setTasks(pr.tasks || [])
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [projectId])

  const createTask = async (data) => {
    const res = await fetch("/api/tasks", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
      },
      body: JSON.stringify({ ...data, project_id: projectId }),
    })
    const result = await res.json()
    if (res.ok) {
      setTasks((prev) => [result, ...prev])
      setNewTaskTitle("")
    } else {
      alert(result.detail || "Failed to create task")
    }
  }

  const updateTask = async (taskId, updates) => {
    const res = await fetch(`/api/tasks/${taskId}`, {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
      },
      body: JSON.stringify(updates),
    })
    const result = await res.json()
    if (res.ok) {
      setTasks((prev) =>
        prev.map((t) => (t.id === taskId ? result : t))
      )
    }
  }

  if (loading) {
    return (
      <main className="min-h-screen bg-background p-8">
        <p className="text-muted-foreground">Loading project...</p>
      </main>
    )
  }

  const columns = {
    todo: { title: "To Do", color: "primary" },
    in_progress: { title: "In Progress", color: "accent" },
    done: { title: "Done", color: "primary-foreground" },
    blocked: { title: "Blocked", color: "destructive" },
  }

  return (
    <main className="min-h-screen bg-background p-8">
      <header className="mb-6">
        <h1 className="text-3xl font-bold mb-2">
          Project Board — Project {projectId}
        </h1>
      </header>

      <div className="mb-4">
        <input
          value={newTaskTitle}
          onChange={(e) => setNewTaskTitle(e.target.value)}
          placeholder="Add a task..."
          className="w-full border rounded px-3 py-2 focus:outline-none focus:ring-2 focus:ring-accent mb-3"
          maxLength={100}
        />
        <button
          onClick={() => {
            if (newTaskTitle.trim()) {
              createTask({ title: newTaskTitle, status: "todo", priority: "medium" })
              setNewTaskTitle("")
            }
          }}
          className="bg-accent text-white px-4 py-2 rounded font-medium hover:bg-accent/90 transition-colors"
        >
          Add Task
        </button>
      </div>

      <div className="grid gap-4">
        {Object.entries(columns).map(([key, col]) => (
          <div
            key={key}
            className="bg-card border-l-4 border-" + col.color + "-500 rounded-xl p-6 min-h-[200px]"
            style={{ backgroundColor: "var(--background)" }}
          >
            <div className="flex justify-between items-start mb-3">
              <h3 className="font-medium text-sm">
                {col.title} {tasks.filter((t) => t.status === key).length}
              </h3>
              <span className="text-xs text-muted-foreground">
                {tasks.filter((t) => t.status === key).length}
              </span>
            </div>
            <div className="space-y-2">
              {tasks
                .filter((t) => t.status === key)
                .map((task) => (
                  <div
                    key={task.id}
                    className="bg-white rounded p-3 cursor-pointer transition-colors hover:bg-gray-100 select-none"
                    style={{ minHeight: "48px" }}
                    onClick={() => updateTask(task.id, { ...task, status: key })},
                  >
                    <p className="font-medium line-clamp-1">{task.title}</p>
                    <p className="text-xs text-muted-foreground line-clamp-1">
                      {task.description || ""}
                    </p>
                  </div>
                ))}
            </div>
          </div>
        ))}
      </div>
    </main>
  )
}
