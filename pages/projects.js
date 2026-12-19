import type { ReactNode } from "react"
import { useState, useEffect } from "react"
import { useForm } from "react-hook-form"
import { useRouter } from "next/router"
import { z } from "zod"

export default function ProjectsPage() {
  const router = useRouter()
  const { register, handleSubmit, reset } = useForm()
  const [projects, setProjects] = useState([])
  const [workspaces, setWorkspaces] = useState([])
  const [loading, setLoading] = useState(true)
  const [workspaceId, setWorkspaceId] = useState(null)

  useEffect(() => {
    // Get workspace from URL or default
    const urlParams = new URLSearchParams(router.query)
    const wsId = urlParams.get("workspace")
    if (wsId) {
      fetch("/api/workspaces", {
        headers: {
          Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
        },
      })
        .then((r) => r.json())
        .then((data) => {
          setWorkspaces(data)
          const ws = data.find((w) => String(w.id) === wsId)
          if (ws) setWorkspaceId(ws.id)
        })
    } else {
      fetch("/api/workspaces", {
        headers: {
          Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
        },
      })
        .then((r) => r.json())
        .then((data) => {
          setWorkspaces(data)
          if (data.length > 0) setWorkspaceId(data[0].id)
        })
    }

    fetch("/api/projects?workspace_id=" + (workspaceId || ""), {
      headers: {
        Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
      },
    })
      .then((r) => r.json())
      .then((data) => {
        setProjects(data)
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [router.query])

  const createProject = async (data) => {
    const res = await fetch("/api/projects", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
      },
      body: JSON.stringify({ ...data, workspace_id: workspaceId }),
    })
    const result = await res.json()
    if (res.ok) {
      setProjects((prev) => [result, ...prev])
      reset()
    } else {
      alert(result.detail || "Failed to create project")
    }
  }

  return (
    <main className="min-h-screen bg-background p-8">
      <header className="mb-6">
        <h1 className="text-3xl font-bold mb-2">
          DevHub AI - Projects
        </h1>
        <p className="text-muted-foreground">
          Create and manage projects within workspaces with task tracking.
        </p>
      </header>

      <div className="mb-6 flex flex-col sm:flex-row gap-2">
        <select
          onChange={(e) => setWorkspaceId(e.target.value)}
          className="border rounded px-3 py-2 focus:outline-none focus:ring-2 focus:ring-accent"
        >
          <option value="">All Workspaces</option>
          {workspaces.map((ws) => (
            <option key={ws.id} value={ws.id}>
              {ws.name}
            </option>
          ))}
        </select>
        <button
          onClick={() => router.push(`/new?workspace=${workspaceId || ""}`)}
          className="bg-accent text-white px-4 py-2 rounded font-medium hover:bg-accent/90 transition-colors ml-2"
        >
          New Project
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {projects.map((pr) => (
          <div
            key={pr.id}
            className="group bg-card border rounded-xl p-6 hover:border-accent transition-colors cursor-pointer"
            onClick={() => router.push(`/project/${pr.id}`)}
          >
            <h3 className="font-semibold mb-2 group-hover:text-accent transition-colors">
              {pr.name}
            </h3>
            <p className="text-sm text-muted-foreground mb-3">
              {pr.description || "No description"}
            </p>
            <p className="text-xs">
              {pr.tasks?.length || 0} tasks
            </p>
          </div>
        ))}
      </div>

      {projects.length === 0 && (
        <p className="mt-8 text-center text-muted-foreground">
          No projects yet. Select a workspace or create a new project.
        </p>
      )}
    </main>
  )
}
