import type { ReactNode } from "react"
import { useState, useEffect } from "react"

export default function AIChatPage() {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState("")
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    // Poll for new messages or initialize AI session
    const interval = setInterval(() => {
      fetch("/api/healthcheck", {
        headers: {
          Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
        },
      })
    }, 3000)
    return () => clearInterval(interval)
  }, [])

  const sendMessage = async () => {
    if (!input.trim()) return
    setLoading(true)
    const msg = { role: "user", content: input }
    setMessages((prev) => [...prev, msg])
    setInput("")
    
    try {
      const res = await fetch("/api/agents/code-review", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${localStorage.getItem("devhub_token")}`,
        },
        body: JSON.stringify({ code: input }),
      })
      const result = await res.json()
      if (res.ok && result.output) {
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: JSON.stringify(result.output) },
        ])
      } else {
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: "Error: " + (result.detail || "Unknown error") },
        ])
      }
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Connection error" },
      ])
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="min-h-screen bg-background p-8">
      <header className="mb-6">
        <h1 className="text-3xl font-bold mb-2">
          AI Assistant
        </h1>
        <p className="text-muted-foreground">
          Get code explanations, bug reports, and task suggestions.
        </p>
      </header>

      <div className="h-96 border rounded-xl bg-card p-6 overflow-y-auto mb-6"
        style={{ backgroundColor: "var(--background)" }}
      >
        {messages.map((msg, i) => (
          <div
            key={i}
            className="mb-4 flex space-x-3"
            style={{ alignSelf: msg.role === "user" ? "flex-end" : "flex-start" }}
          >
            <div
              className={`px-4 py-2 rounded-lg max-w-[80%] ${
                msg.role === "user"
                  ? "bg-primary/20 text-primary"
                  : "bg-secondary/20 text-secondary"
              }`}
            >
              <p className="whitespace-pre-wrap">{msg.content}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="pt-4 border-t flex">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Type a message or paste code..."
          className="flex-1 border rounded-l-xl py-2 px-3 focus:outline-none focus:ring-2 focus:ring-accent"
          maxLength={500}
        />
        <button
          onClick={sendMessage}
          disabled={loading}
          className="bg-accent text-white px-4 py-2 rounded-r-xl font-medium hover:bg-accent/90 transition-colors"
        >
          {loading ? "Sending..." : "Send"}
        </button>
      </div>
    </main>
  )
}
