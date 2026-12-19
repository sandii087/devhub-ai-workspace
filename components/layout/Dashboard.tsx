import React from "react"

interface DashboardProps {
  workspacesCount: number
  projectsCount: number
  recentActivity: { id: string; title: string; status: "todo" | "in_progress" | "done" }[]
}

export function Dashboard({ workspacesCount, projectsCount, recentActivity }: DashboardProps) {
  return (
    <section className="pt-8">
      <div className="grid max-w-7xl mx-auto grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-6 bg-[var(--card)] border border-[var(--border)] rounded-xl">
          <div className="text-3xl font-bold text-[var(--primary)]">{workspacesCount}</div>
          <div className="text-[var(--muted-foreground)] mb-1">Workspaces</div>
        </div>
        <div className="p-6 bg-[var(--card)] border border-[var(--border)] rounded-xl">
          <div className="text-3xl font-bold text-[var(--primary)]">{projectsCount}</div>
          <div className="text-[var(--muted-foreground)] mb-1">Projects</div>
        </div>
        <div className="p-6 bg-[var(--card)] border border-[var(--border)] rounded-xl">
          <div className="text-3xl font-bold text-[var(--primary)]">{recentActivity.length}</div>
          <div className="text-[var(--muted-foreground)] mb-1">Active Today</div>
        </div>
        <div className="p-6 bg-[var(--card)] border border-[var(--border)] rounded-xl">
          <div className="text-3xl font-bold text-[var(--primary)]">25+</div>
          <div className="text-[var(--muted-foreground)] mb-1">AI Models</div>
        </div>
      </div>
    </section>
  )
}
