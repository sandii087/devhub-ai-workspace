import React, { useState, useEffect } from "react"
import { useForm } from "react-hook-form"
import { useRouter } from "next/router"

export default function WorkspacesPage() {
  const router = useRouter()
  const [workspaces, setWorkspaces] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetch("/api/workspaces", {
      method: "GET",
    })
      .then((res) => res.json())
      .then((data) => {
        setWorkspaces(data)
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [])

  const onCreate = async (e) => {
    e.preventDefault()
    setLoading(true)
    try {
      const res = await fetch("/api/workspaces", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: "New Workspace" }),
      })
      const result = await res.json()
      setWorkspaces((prev) => [...prev, result])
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
          <form onSubmit={onCreate} className="mt-6">
            <div>
              <label>Name</label>
              <input
                type="text"
                className="w-full border rounded px-3 py-2 mb-3"
                defaultValue="New Workspace"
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
