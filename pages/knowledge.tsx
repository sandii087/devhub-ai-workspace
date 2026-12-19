import { useMemo, useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"

type Doc = { id: string; title: string; tags: string[]; content: string }

const DOCS: Doc[] = [
  {
    id: "d1",
    title: "Deployment runbook",
    tags: ["deploy", "render", "vercel"],
    content:
      "Backend deploys to Render from the main branch using uvicorn main:app. Frontend deploys to Vercel. DATABASE_URL and GEMINI_API_KEY are set as environment variables, never committed.",
  },
  {
    id: "d2",
    title: "Agent architecture",
    tags: ["agents", "architecture"],
    content:
      "Seven agents extend BaseAgent: code review, debugging, testing/QA, documentation, project planning, AI evaluation and repository analysis. Agent runs are persisted and can be scored in the evaluation lab.",
  },
  {
    id: "d3",
    title: "Authentication & roles",
    tags: ["auth", "security"],
    content:
      "JWT HS256 tokens with PBKDF2 password hashing. Roles include admin, developer, reviewer, viewer and guest. Guests can only view demos.",
  },
]

function tokenize(q: string) {
  return q.toLowerCase().split(/\s+/).filter(Boolean)
}

export default function KnowledgePage() {
  const [q, setQ] = useState("")
  const results = useMemo(() => {
    const terms = tokenize(q)
    if (terms.length === 0) return DOCS
    return DOCS.map((d) => {
      const text = (d.title + " " + d.tags.join(" ") + " " + d.content).toLowerCase()
      const score = terms.reduce((s, t) => s + (text.includes(t) ? 1 : 0), 0)
      return { d, score }
    })
      .filter((x) => x.score > 0)
      .sort((a, b) => b.score - a.score)
      .map((x) => x.d)
  }, [q])

  return (
    <AppShell
      title="Knowledge Base"
      subtitle="Keyword-grounded retrieval over workspace docs. The RAG interface runs locally in your browser today; vector search via pgvector is on the roadmap."
    >
      <Card className="mb-6">
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ask something… e.g. 'how does auth work?'"
          className="w-full bg-background border border-input rounded-md px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </Card>

      <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
        {results.map((d) => (
          <Card key={d.id}>
            <h3 className="font-semibold mb-2">{d.title}</h3>
            <p className="text-sm text-muted-foreground mb-3">{d.content}</p>
            <div className="flex flex-wrap gap-1">
              {d.tags.map((t) => (
                <span key={t} className="text-[10px] px-2 py-0.5 rounded-full border border-border text-muted-foreground">
                  {t}
                </span>
              ))}
            </div>
          </Card>
        ))}
        {results.length === 0 && <p className="text-sm text-muted-foreground">No documents matched “{q}”.</p>}
      </div>
    </AppShell>
  )
}
