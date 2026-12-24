import { readdirSync, readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const ROOT = join(__dirname, "..", "..")
const PAGES_DIR = join(ROOT, "pages")

function pageSources(): Array<[string, string]> {
  return readdirSync(PAGES_DIR)
    .filter((name) => name.endsWith(".tsx"))
    .map((name) => [name, readFileSync(join(PAGES_DIR, name), "utf8")])
}

describe("frontend copy accuracy", () => {
  it("does not claim an unconfigured Gemini/LLM provider or model count", () => {
    for (const [name, source] of pageSources()) {
      expect(source, name).not.toMatch(/gemini/i)
      expect(source, name).not.toMatch(/25\+/)
      expect(source, name).not.toMatch(/grounded answers/i)
      expect(source, name).not.toMatch(/RAG interface/i)
    }
  })

  it("states that LLM integration and RAG are separate milestones", () => {
    const pages = Object.fromEntries(pageSources())
    expect(pages["agents.tsx"]).toMatch(/No LLM provider is configured yet/i)
    expect(pages["ai-chat.tsx"]).toMatch(/not an LLM chat/i)
    expect(pages["evaluation.tsx"]).toMatch(/No LLM judge is configured yet/i)
    expect(pages["knowledge.tsx"]).toMatch(/no backend ingestion, embeddings or RAG integration yet/i)
    expect(pages["index.tsx"]).toMatch(/LLM integration/)
  })
})
