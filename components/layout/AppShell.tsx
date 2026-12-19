import React, { useEffect, useState } from "react"
import Link from "next/link"
import { useRouter } from "next/router"
import { backendHealth, getToken, setToken } from "../../lib/api"

const NAV = [
  { href: "/", label: "Dashboard" },
  { href: "/workspaces", label: "Workspaces" },
  { href: "/projects", label: "Projects" },
  { href: "/project-board", label: "Kanban Board" },
  { href: "/ai-chat", label: "AI Assistant" },
  { href: "/agents", label: "AI Agents" },
  { href: "/evaluation", label: "Evaluation Lab" },
  { href: "/knowledge", label: "Knowledge Base" },
  { href: "/repos", label: "Repositories" },
  { href: "/demo", label: "Recruiter Demo" },
]

export function AppShell({ children, title, subtitle }: { children: React.ReactNode; title: string; subtitle?: string }) {
  const router = useRouter()
  const [open, setOpen] = useState(false)
  const [backend, setBackend] = useState<"checking" | "online" | "offline">("checking")
  const [authed, setAuthed] = useState(false)

  useEffect(() => {
    setAuthed(!!getToken())
    backendHealth()
      .then(() => setBackend("online"))
      .catch(() => setBackend("offline"))
  }, [])

  const logout = () => {
    setToken(null)
    setAuthed(false)
    router.push("/login")
  }

  return (
    <div className="min-h-screen bg-background text-foreground flex">
      {/* Sidebar */}
      <aside
        className={
          "fixed inset-y-0 left-0 z-40 w-64 bg-sidebar text-sidebar-foreground border-r border-border transform transition-transform duration-200 lg:translate-x-0 lg:static lg:shrink-0 " +
          (open ? "translate-x-0" : "-translate-x-full")
        }
      >
        <div className="h-14 flex items-center px-5 border-b border-border">
          <Link href="/" className="text-lg font-bold tracking-wide">
            Dev<span className="text-accent">Hub</span> AI
          </Link>
        </div>
        <nav className="p-3 space-y-1 overflow-y-auto h-[calc(100vh-8rem)]">
          {NAV.map((item) => {
            const active = router.pathname === item.href
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setOpen(false)}
                className={
                  "block rounded-md px-3 py-2 text-sm font-medium transition-colors " +
                  (active
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:bg-sidebar-accent hover:text-foreground")
                }
              >
                {item.label}
              </Link>
            )
          })}
        </nav>
        <div className="absolute bottom-0 left-0 right-0 p-4 border-t border-border text-xs flex items-center justify-between">
          <span className="flex items-center gap-2">
            <span
              className={
                "inline-block h-2 w-2 rounded-full " +
                (backend === "online"
                  ? "bg-emerald-500"
                  : backend === "offline"
                  ? "bg-red-500"
                  : "bg-yellow-500 animate-pulse")
              }
            />
            Backend {backend}
          </span>
          {authed && (
            <button onClick={logout} className="text-muted-foreground hover:text-foreground">
              Sign out
            </button>
          )}
        </div>
      </aside>

      {open && <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setOpen(false)} />}

      {/* Main */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 flex items-center gap-3 px-4 border-b border-border bg-background/80 backdrop-blur sticky top-0 z-20">
          <button
            onClick={() => setOpen(true)}
            className="lg:hidden p-2 rounded-md border border-border hover:bg-muted"
            aria-label="Open navigation"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>
          <div className="flex-1 min-w-0">
            <h1 className="text-sm font-semibold truncate">{title}</h1>
          </div>
          {!authed && (
            <Link href="/login" className="text-xs px-3 py-1.5 rounded-md bg-primary text-primary-foreground hover:opacity-90">
              Sign in
            </Link>
          )}
        </header>
        <main className="flex-1 p-4 md:p-8 max-w-[1400px] w-full mx-auto">
          {subtitle && <p className="text-muted-foreground mb-6 text-sm">{subtitle}</p>}
          {children}
        </main>
      </div>
    </div>
  )
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={"bg-card border border-border rounded-xl p-5 " + className}>{children}</div>
}

export function Stat({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <Card>
      <div className="text-2xl font-bold text-accent">{value}</div>
      <div className="text-sm mt-1">{label}</div>
      {hint && <div className="text-xs text-muted-foreground mt-1">{hint}</div>}
    </Card>
  )
}
