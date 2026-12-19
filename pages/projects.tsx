import type { ReactNode } from "react"
import { useState, useEffect } from "react"
import { useForm } from "react-hook-form"
import { useRouter } from "next/router"
import { z } from "zod"

const projectSchema = z.object({
  title: z.string().min(1),
  description: z.string().optional(),
})

export default function ProjectsPage() {
  const router = useRouter()
  const { register, handleSubmit, reset } = useForm()
  const [projects, setProjects] = useState<any[]>([])
  const [workspaces, setWorkspaces] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [workspaceId, setWorkspaceId] = useState<string | null>(null)

  useEffect(() => {
    // Get workspace from URL or default
    const urlParams = new URLSearchParams(
      router.query as Record<string, string>
    )
    const wsId = urlParams.get("workspace")
    if (wsId) {
      fetch("/api/workspaces", {
        method: "GET",
      })
        .then((res) => res.json())
        .then((data) => {
          setWorkspaces(data)
          setLoading(false)
        })
        .catch(() => setLoading(false))
    } else {
      setLoading(false)
    }
  }, [router.query])

  const onSubmit = async (data: any) => {
    setLoading(true)
    try {
      const res = await fetch("/api/workspaces", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      })
      const result = await res.json()
      setProjects((prev) => [...prev, result])
      reset()
      setLoading(false)
    } catch (e) {
      alert("Error creating workspace")
      setLoading(false)
    }
  }

  return (
    <div className="p-6">
      <h2 className="text-xl font-bold mb-6">Workspaces</h2>
      {loading ? (
        <p>Loading workspaces...</p>
      ) : (
        <div>
          {workspaces.map((ws) => (
            <div key={ws.id} className="p-3 border rounded mb-2">
              <h3>{ws.name}</h3>
            </div>
          ))}
          <form
            onSubmit={handleSubmit(onSubmit)}
            className="mt-6"
          >
            <div>
              <label>Title</label>
              <input
                {...register("title")}
                type="text"
                className="w-full border rounded px-3 py-2 mb-3"
                defaultValue=""
              />
            </div>
            <button type="submit" className="bg-accent text-white px-4 py-2 rounded">
              Create Workspace
            </button>
          </form>
        </div>
      )}
    </div>
  )
}
