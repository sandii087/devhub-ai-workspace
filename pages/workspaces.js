import type { ReactNode } from "react"
import { useState, useEffect } from "react"
import { useForm } from "react-hook-form"
import { useRouter } from "next/router"
import { z } from "zod"

export default function WorkspacesPage() {
  const router = useRouter()
  const { register, handleSubmit, reset, watch } = useForm()
  const [workspaces, setWorkspaces] = useState([])
  const [loading, setLoading] = useState(true)
  const [modalOpen, setModalOpen] = useState(false)
  const [editingId, setEditingId] = useState(null)

  useEffect(() => {
    fetch("/api/workspaces", {
      headers: {
        Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
      },
    })
      .then((r) => r.json())
      .then((data) => {
        setWorkspaces(data)
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [])

  const createWorkspace = async (data) => {
    const res = await fetch("/api/workspaces", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
      },
      body: JSON.stringify(data),
    })
    const result = await res.json()
    if (res.ok) {
      setWorkspaces((prev) => [result, ...prev])
      reset()
      setModalOpen(false)
    } else {
      alert(result.detail || "Failed to create workspace")
    }
  }

  return (
    <main className="min-h-screen bg-background p-8">
      <header className="mb-8">
        <h1 className="text-3xl font-bold mb-2">
          DevHub AI - Workspaces
        </h1>
        <p className="text-muted-foreground">
          Organize work into separate workspaces with permission-based access.
        </p>
      </header>

      <div className="mb-6">
        <button
          onClick={() => setModalOpen(true)}
          className="bg-accent text-white px-4 py-2 rounded font-medium hover:bg-accent/90 transition-colors"
        >
          Create Workspace
        </button>
      </div>

      {modalOpen && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-card rounded-xl p-6 max-w-md w-full">
            <h3 className="text-xl font-bold mb-4">
              {editingId ? "Edit Workspace" : "Create Workspace"}
            </h3>
            <form
              onSubmit={handleSubmit((data) => {
                if (editingId) {
                  // Update workspace - simplified
                  setModalOpen(false)
                } else {
                  createWorkspace(data)
                }
              })}
            >
              <input
                type="text"
                placeholder="Workspace name"
                className="w-full border rounded px-3 py-2 mb-4 focus:outline-none focus:ring-2 focus:ring-accent"
                defaultValue={watch("name")}
                required
              />
              <button
                type="submit"
                className="w-full bg-primary text-white py-2 rounded font-medium hover:bg-primary/90 transition-colors"
              >
                {editingId ? "Update" : "Create"}
              </button>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="mt-2 w-full text-sm text-muted-underline"
              >
                Cancel
              </button>
            </form>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {workspaces.map((ws) => (
          <div
            key={ws.id}
            className="group bg-card border rounded-xl p-6 hover:border-accent transition-colors cursor-pointer"
            onClick={() => router.push(`/projects/${ws.id}`)}
          >
            <h3 className="font-semibold mb-2 group-hover:text-accent transition-colors">
              {ws.name}
            </h3>
            <p className="text-sm text-muted-foreground mb-3">
              {ws.description || "No description"}
            </p>
            <p className="text-xs">
              {ws.projects?.length || 0} projects
            </p>
          </div>
        ))}
      </div>

      {workspaces.length === 0 && (
        <p className="mt-8 text-center text-muted-foreground">
          No workspaces yet. Create your first workspace above.
        </p>
      )}
    </main>
  )
}
