import { useState } from "react"
import { useRouter } from "next/router"
import Link from "next/link"
import { AppShell, Card } from "../components/layout/AppShell"
import { login, register } from "../lib/api"

export default function LoginPage() {
  const router = useRouter()
  const [mode, setMode] = useState<"login" | "register">("login")
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      const fn = mode === "login" ? login : register
      const data = await fn(username.trim(), password)
      setOk(`Signed in as ${data.user?.username ?? username}`)
      setTimeout(() => router.push("/"), 600)
    } catch (err: any) {
      setError(err?.message || "Authentication failed")
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell title="Authentication" subtitle="Sign in to the DevHub AI backend (Render).">
      <div className="max-w-md mx-auto">
        <Card>
          <div className="flex gap-2 mb-6">
            <button
              onClick={() => setMode("login")}
              className={"flex-1 py-2 rounded-md text-sm font-medium " + (mode === "login" ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground")}
            >
              Sign in
            </button>
            <button
              onClick={() => setMode("register")}
              className={"flex-1 py-2 rounded-md text-sm font-medium " + (mode === "register" ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground")}
            >
              Register
            </button>
          </div>

          <form onSubmit={submit} className="space-y-4">
            <div>
              <label htmlFor="username" className="block text-sm mb-1">Username</label>
              <input
                id="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                autoComplete="username"
                className="w-full bg-background border border-input rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            <div>
              <label htmlFor="password" className="block text-sm mb-1">Password</label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={6}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                className="w-full bg-background border border-input rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            {error && <p className="text-sm text-red-400 break-words">{error}</p>}
            {ok && <p className="text-sm text-emerald-400">{ok}</p>}
            <button
              type="submit"
              disabled={busy}
              className="w-full py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90 disabled:opacity-50"
            >
              {busy ? "Working…" : mode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>
        </Card>
        <p className="text-xs text-muted-foreground text-center mt-4">
          No account? <Link href="/demo" className="text-accent hover:underline">Try the demo instead</Link>
        </p>
      </div>
    </AppShell>
  )
}
