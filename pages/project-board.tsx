import type { ReactNode } from "react"

interface Column {
  title: string
  color: string
  tasks: any[]
}

interface ProjectBoardProps {
  columns?: Record<string, Column>
  tasks?: any[]
}

export default function ProjectBoard({ columns = {}, tasks = [] }: ProjectBoardProps) {
  return (
    <div className="grid gap-4">
      {Object.entries(columns || {}).map(([key, col]) => (
        <div
          key={key}
          className={`bg-card border-l-4 border-${col.color}-500 rounded-xl p-6 min-h-[200px]`}
          style={{ backgroundColor: "var(--background)" }}
        >
          <div className="flex justify-between items-start mb-3">
            <h3 className="font-medium text-sm">
              {col.title} {tasks.filter((t) => t.status === key).length}
            </h3>
            <span className="text-xs text-muted-foreground">
              {tasks.filter((t) => t.status === key).length}
            </span>
          </div>
          <div>
            {tasks.filter((t) => t.status === key).map((task) => (
              <div
                key={task.id}
                className="p-2 border rounded-minimal hover:bg-accent/10 transition-colors"
              >
                <span className="font-medium">{task.title}</span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
