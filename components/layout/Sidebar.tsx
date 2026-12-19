import React from "react"

interface SidebarProps {
  isCollapsed: boolean
  setIsCollapsed: React.Dispatch<React.SetStateAction<boolean>>
  onMenuItemClick: (page: string) => void
  activePage: string
}

export function Sidebar({
  isCollapsed,
  setIsCollapsed,
  onMenuItemClick,
  activePage,
}: SidebarProps) {
  const items = [
    { name: "Dashboard", path: "/" },
    { name: "Workspaces", path: "/workspaces" },
    { name: "Projects", path: "/projects" },
    { name: "AI Chat", path: "/ai/chat" },
    { name: "AI Agents", path: "/agents" },
    { name: "Evaluation", path: "/evaluation" },
    { name: "Knowledge Base", path: "/knowledge" },
    { name: "Repositories", path: "/repos" },
  ]

  return (
    <aside
      className="fixed left-0 top-0 h-full w-64 bg-[var(--sidebar-background)] text-[var(--sidebar-foreground)] transition-all duration-300 border-r border-[var(--border)] shrink-0"
    >
      <div className="h-14 flex items-center px-4 border-b border-[var(--border)]">
        <span className="text-xl font-bold tracking-wider">DevHub AI</span>
      </div>
      <nav className="mt-6 flex flex-col gap-2">
        {items.map((item) => (
          <button
            key={item.name}
            onClick={() => onMenuItemClick(item.path)}
            className={
              "flex items-center rounded-md px-3 py-2 text-sm font-medium transition-colors " +
              (activePage === item.path
                ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                : "hover:bg-[var(--card)] hover:text-[var(--foreground)]")
            }
          >
            <span className="w-4 h-4 flex-shrink-0">⚡</span>
            <span className="flex-1">{item.name}</span>
          </button>
        ))}
      </nav>
      <div className="mt--auto border-t border-[var(--border)] pt-6">
        <button
          onClick={() => setIsCollapsed(!isCollapsed)}
          className="w-full flex items-center justify-between px-3 py-2 text-xs font-medium text-[var(--muted-foreground)] transition-transform">
          {isCollapsed ? "Expand" : "Collapse"}
        </button>
      </div>
    </aside>
  )
}
