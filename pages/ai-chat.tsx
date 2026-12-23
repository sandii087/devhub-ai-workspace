import { useRef, useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"
import { api } from "../lib/api"

type Msg = { role: "user" | "assistant"; content: string }

const SAMPLE = `def divide(a, b):
    return a / b
`

export default function AIChatPage() {
  const [messages, setMessages] = useState<Msg[]>([
    {
      role: "assistant",
      content:
        "Paste code to run the deterministic, rule-based DevHub code-review agent. Sign in first to authorize the API call.",
    },
  ])
  const [input, setInput] = useState(SAMPLE)
  const [busy, setBusy] = useState(false)
  const scroller = useRef<HTMLDivElement>(null)

  const send = async () => {
    if (!input.trim() || busy) return
    const code = input
    setMessages((m) => [...m, { role: "user", content: code }])
    setInput("")
    setBusy(true)
    try {
      const res = await api<any>("/api/agents/code-review/", {
        method: "POST",
        body: JSON.stringify({ code, language: "python" }),
      })
      const text =
        typeof res === "string"
          ? res
          : res.output
          ? typeof res.output === "string"
            ? res.output
            : JSON.stringify(res.output, null, 2)
          : res.message
          ? `${res.message} (the backend endpoint is not yet wired to the agent)`
          : JSON.stringify(res, null, 2)
      setMessages((m) => [...m, { role: "assistant", content: text }])
    } catch (err: any) {
      setMessages((m) => [...m, { role: "assistant", content: `Backend error: ${err?.message || err}` }])
    } finally {
      setBusy(false)
      requestAnimationFrame(() => scroller.current?.scrollTo({ top: 999999, behavior: "smooth" }))
    }
  }

  return (
    <AppShell title="Code Review Assistant" subtitle="Rule-based static code review via the DevHub agent API. This is not an LLM chat.">
      <Card className="flex flex-col h-[70vh]">
        <div ref={scroller} className="flex-1 overflow-y-auto space-y-4 pr-2">
          {messages.map((m, i) => (
            <div key={i} className={"flex " + (m.role === "user" ? "justify-end" : "justify-start")}>
              <div
                className={
                  "max-w-[85%] rounded-lg px-4 py-2 text-sm whitespace-pre-wrap break-words " +
                  (m.role === "user" ? "bg-primary/25 text-foreground" : "bg-muted text-foreground")
                }
              >
                {m.content}
              </div>
            </div>
          ))}
          {busy && <div className="text-xs text-muted-foreground animate-pulse">Agent is reviewing…</div>}
        </div>
        <div className="border-t border-border pt-3 mt-3 flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send()
            }}
            rows={3}
            placeholder="Paste code… (Cmd/Ctrl+Enter to send)"
            className="flex-1 bg-background border border-input rounded-md px-3 py-2 text-sm font-mono resize-none focus:outline-none focus:ring-2 focus:ring-ring"
          />
          <button
            onClick={send}
            disabled={busy}
            className="px-4 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90 disabled:opacity-50 self-stretch"
          >
            {busy ? "…" : "Send"}
          </button>
        </div>
      </Card>
    </AppShell>
  )
}
