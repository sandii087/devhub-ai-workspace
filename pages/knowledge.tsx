import { useMemo, useState } from "react"
import { AppShell, Card } from "../components/layout/AppShell"

type Doc = { id: string; title: string; tags: string[]; content: string }

const DOCS: Doc[] = [
  {
    id: "d1",
    title: "Deployment runbook",
    tags: ["deploy", "render", "vercel"],
    content:
      "Backend deploys to Render with uvicorn main:app. Frontend deploys to Vercel. Hosted environments require DATABASE_URL, SECRET_KEY, ENVIRONMENT, PBKDF2_SALT and DB_SSL_MODE; secrets are never committed. No LLM API key is used today.",
  },
  {
    id: "d2",
    title: "Agent architecture",
    tags: ["agents", "architecture"],
    content:
      "Seven agents extend BaseAgent in code. Only rule-based code review and heuristic evaluation are exposed as authenticated API endpoints; the others are not deployed. LLM-backed agents are a separate milestone.",
  },
  {
    id: "d3",
    title: "Authentication & roles",
    tags: ["auth", "security"],
    content:
      "JWT HS256 tokens with scrypt password hashing (legacy PBKDF2 hashes upgrade on login). Roles include admin, developer, reviewer, viewer and guest. Guest access is limited to public health and demo endpoints.",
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
      subtitle="Local keyword search over a few built-in notes in your browser. There is no backend ingestion, embeddings or RAG integration yet; vector search via pgvector is a separate milestone."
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
