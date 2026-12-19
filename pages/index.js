import type { ReactNode } from "react"
import { useEffect, useState } from "react"

export default function Home() {
  const [user, setUser] = useState(null)

  useEffect(() => {
    fetch("/api/healthcheck")
      .then((r) => r.json())
      .then((d) => console.log("Health:", d))
      .catch(console.error)
  }, [])

  return (
    <main className="min-h-screen bg-background p-8">
      <h1 className="text-4xl font-bold mb-6">
        DevHub AI — Developer Collaboration Platform
      </h1>
      <p className="text-lg text-muted-foreground">
        AI-powered workspace for teams to collaborate on code, tasks, and projects.
      </p>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-8">
        <div
          className="p-6 border rounded-xl hover:border-accent transition-colors"
        >
          <h3 className="font-semibold mb-2">Workspaces</h3>
          <p className="text-muted-foreground mb-4">
            Organize work into separate workspaces with permission-based access.
          </p>
          <a href="/workspaces" className="mt-3 text-accent underline">
            Manage Workspaces
          </a>
        </div>
        <div
          className="p-6 border rounded-xl hover:border-accent transition-colors"
        >
          <h3 className="font-semibold mb-2">Projects</h3>
          <p className="text-muted-foreground mb-4">
            Create and manage projects within workspaces with task tracking.
          </p>
          <a href="/projects" className="mt-3 text-accent underline">
            View Projects
          </a>
        </div>
        <div
          className="p-6 border rounded-xl hover:border-accent transition-colors"
        >
          <h3 className="font-semibold mb-2">AI Assistant</h3>
          <p className="text-muted-foreground mb-4">
            Get code explanations, bug reports, and task suggestions from our AI assistant.
          </p>
          <a href="/ai/chat" className="mt-3 text-accent inline-block">
            Chat with AI
          </a>
        </div>
      </div>
    </main>
  )
}
