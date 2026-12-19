import type { ReactNode } from "react"
import { useState, useEffect } from "react"

export default function DemoPage() {
  const [userRole, setUserRole] = useState("guest")
  const [workspaces, setWorkspaces] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    // Check auth status
    const token = localStorage.getItem("devhub_token")
    if (token) {
      fetch("/api/auth/me", {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((r) => r.json())
        .then((data) => {
          setUserRole(data.role || "guest")
          fetch("/api/workspaces", {
            headers: { Authorization: `Bearer ${token}` },
          })
            .then((r) => r.json())
            .then(setWorkspaces)
          setLoading(false)
        })
    } else {
      setLoading(false)
    }
  }, [])

  const guestPerms = [
    "view_demos only - cannot modify projects or tasks",
    "Isolated synthetic workspaces",
    "No real code at risk",
  ]

  const developerPerms = [
    "manage projects and tasks",
    "import GitHub repositories",
    "full collaboration features",
  ]

  const reviewerPerms = [
    "view projects",
    "submit evaluations",
    "code quality assessment",
  ]

  return (
    <main className="min-h-screen bg-background p-8">
      <header className="mb-6">
        <h1 className="text-3xl font-bold mb-2">
          Recruiter Demo
        </h1>
      </header>

      <div className="mb-4">
        <p className="text-sm text-muted-foreground">
          Role: <strong>{userRole.toUpperCase()}</strong>
        </p>
      </div>

      <div className="accordion mb-6">
        <div>
          <button
            className="w-full justify-between py-2 text-left"
          >
            <span>Guest Permissions</span>
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M5 12h14M12 5l7 7-7 7" />
            </svg>
          </button>
          <div>
            <ul className="pl-4 space-y-1">
              {guestPerms.map((p) => (
                <li key={p} className="text-sm text-muted-foreground">
                  <span dangerouslySetInnerHTML={{ __html: p }} />
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div>
          <button
            className="w-full justify-between py-2 text-left"
          >
            <span>Developer Permissions</span>
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M5 12h14M12 5l7 7-7 7" />
            </svg>
          </button>
          <div>
            <ul className="pl-4 space-y-1">
              {developerPerms.map((p) => (
                <li key={p} className="text-sm text-muted-foreground">
                  <span dangerouslySetInnerHTML={{ __html: p }} />
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div>
          <button
            className="w-full justify-between py-2 text-left"
          >
            <span>Reviewer Permissions</span>
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M5 12h14M12 5l7 7-7 7" />
            </svg>
          </button>
          <div>
            <ul className="pl-4 space-y-1">
              {reviewerPerms.map((p) => (
                <li key={p} className="text-sm text-muted-foreground">
                  <span dangerouslySetInnerHTML={{ __html: p }} />
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-card border rounded-xl p-6">
          <h3 className="font-semibold mb-3">Synthetic Workspace Demo</h3>
          <p className="text-muted-foreground mb-4">
            Isolated workspaces with synthetic data. No real code executes. All
            AI responses are heuristic/evaluated.
          </p>
          <ul className="text-sm text-muted-foreground">
            <li>✓ Safe environment for recruiter evaluation</li>
            <li>✓ Restricted modifications</li>
            <li>✓ Clear feature labeling</li>
            <li>✓ No credential exposure</li>
          </ul>
        </div>
        <div className="bg-card border rounded-xl p-6">
          <h3 className="font-semibold mb-3">Feature Status</h3>
          <ul className="text-sm text-muted-foreground">
            <li>Code Review Agent: ✓ Working</li>
            <li>Debugging Agent: ✓ Working</li>
            <li>Testing QA: ✓ Working</li>
            <li>Documentation: ✓ Working</li>
            <li>Project Planning: ✓ Working</li>
            <li>AI Evaluation: ✓ Working</li>
            <li>GitHub Integration: ← Requires OAuth</li>
            <li>Live AI Models: ← Requires API key</li>
          </ul>
        </div>
      </div>

      {loading || !workspaces.length ? (
        <p className="mt-8 text-center text-muted-foreground">
          Loading demo environment...
        </p>
      ) : (
        <div>
          <p className="text-sm text-muted-foreground mb-4">
            Your workspaces:
          </p>
          <ul className="text-disc space-y-1">
            {workspaces.map((ws) => (
              <li key={ws.id} className="text-sm">
                {ws.name}
              </li>
            ))}
          </ul>
        </div>
      )}
    </main>
  )
}
