import React from "react"

interface Task {
  id: string
  title: string
  status: "todo" | "in_progress" | "done"
}

interface Column {
  id: string
  title: string
  tasks: Task[]
}

interface KanbanBoardProps {
  columns: Column[]
}

export function KanbanBoard({ columns }: KanbanBoardProps) {
  return (
    <div className="space-y-6">
      {columns.map((column) => (
        <div key={column.id} className="bg-[var(--card)] border border-[var(--border)] rounded-xl overflow-hidden">
          <div className="p-4 border-b border-[var(--border)] flex items-center justify-between">
            <h3 className="font-medium">{column.title}</h3>
            <span className="text-[var(--muted-foreground)] text-sm">{column.tasks.length} tasks</span>
          </div>
          <div className="p-4 h-[400px] overflow-y-auto">
            {column.tasks.map((task) => (
              <div
                key={task.id}
                className="p-3 border-b last:border-0 cursor-default hover:bg-[var(--muted)] transition-colors"
              >
                <span className="font-medium">{task.title}</span>
                <span className="text-[var(--muted-foreground)] text-xs ml-2">{task.status}</span>
              </div>
            ))}
          </div>
          <button className="p-2 text-xs text-[var(--accent)] hover:underline mt-2 block">
            Add Task
          </button>
        </div>
      ))}
    </div>
  )
}
