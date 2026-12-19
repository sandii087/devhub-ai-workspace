import React from "react"

interface PageHeaderProps {
  title: string
  subtitle?: string
  showSidebar: boolean
}

export function PageHeader({ title, subtitle, showSidebar }: PageHeaderProps) {
  return (
    <header className="border-b border-[var(--border)] pb-6 mb-8">
      <div className="flex justify-between items-start">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight [--_var:var(--primary)]">{title}</h1>
          {subtitle && <p className="text-[var(--muted-foreground)] mb-2">{subtitle}</p>}
        </div>
        <button
          onClick={() => window.location.href = "/"}
          className="hidden sm:flex items-center gap-2 px-4 py-2 bg-[var(--card)] border border-[var(--border)] rounded-md hover:bg-[var(--muted)] transition-colors"
        >
          <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 6v5a2 2 0 01-2 2H5a2 2 0 01-2-2v-5m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          Home
        </button>
      </div>
    </header>
  )
}
