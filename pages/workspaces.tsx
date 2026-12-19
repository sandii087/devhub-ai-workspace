import { useEffect, useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"
import { api, getToken } from "../lib/api"

type Workspace = { id: number; name: string; created_at?: string; local?: boolean }

const LS_KEY = "devhub_workspaces"

function loadLocal(): Workspace[] {
  if (typeof window === "undefined") return []
  try {
    return JSON.parse(window.localStorage.getItem(LS_KEY) || "[]")
  } catch {
    return []
  }
}

function saveLocal(list: Workspace[]) {
  window.localStorage.setItem(LS_KEY, JSON.stringify(list))
}

export default function WorkspacesPage() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([])
  const [name, setName] = useState("")
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const authed = typeof window !== "undefined" && !!getToken()

  useEffect(() => {
    setWorkspaces(loadLocal())
  }, [])

  const create = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    setBusy(true)
    setError(null)
    setNote(null)
    try {
      if (getToken()) {
        const ws = await api<Workspace>("/api/workspaces/", {
          method: "POST",
          body: JSON.stringify({ name: name.trim(), description: "" }),
        })
        const next = [{ ...ws, local: false }, ...workspaces]
        setWorkspaces(next)
        saveLocal(next)
        setNote("Workspace created on the live backend and cached locally.")
      } else {
        const ws: Workspace = { id: Date.now(), name: name.trim(), created_at: new Date().toISOString(), local: true }
        const next = [ws, ...workspaces]
        setWorkspaces(next)
        saveLocal(next)
        setNote("Demo mode: saved locally. Sign in to persist to the backend.")
      }
      setName("")
    } catch (err: any) {
      setError(err?.message || "Failed to create workspace")
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell title="Workspaces" subtitle="Create and organize workspaces. Live persistence requires sign-in.">
      <div className="grid lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <h2 className="font-semibold mb-3">New workspace</h2>
          <form onSubmit={create} className="space-y-3">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Workspace name"
              required
              className="w-full bg-background border border-input rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
            <button
              type="submit"
              disabled={busy}
              className="w-full py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90 disabled:opacity-50"
            >
              {busy ? "Creating…" : "Create workspace"}
            </button>
          </form>
          {!authed && <p className="text-xs text-muted-foreground mt-3">Not signed in: entries are stored locally only.</p>}
          {note && <p className="text-xs text-emerald-400 mt-3">{note}</p>}
          {error && <p className="text-xs text-red-400 mt-3 break-words">{error}</p>}
        </Card>

        <Card className="lg:col-span-2">
          <h2 className="font-semibold mb-3">Your workspaces</h2>
          {workspaces.length === 0 ? (
            <p className="text-sm text-muted-foreground">No workspaces yet. Create one to get started.</p>
          ) : (
            <ul className="divide-y divide-border">
              {workspaces.map((ws) => (
                <li key={ws.id} className="py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-medium truncate">{ws.name}</div>
                    <div className="text-xs text-muted-foreground">
                      {ws.created_at ? new Date(ws.created_at).toLocaleString() : ""}
                    </div>
                  </div>
                  <span className="text-xs px-2 py-0.5 rounded-full border border-border text-muted-foreground shrink-0">
                    {ws.local ? "local" : "backend"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </AppShell>
  )
}
