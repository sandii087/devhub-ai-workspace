import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { API_HOST, API_URL, api, getToken, setToken } from "../../lib/api"

describe("api host", () => {
  it("derives the displayed backend host from the configured API URL", () => {
    expect(API_HOST).toBe(new URL(API_URL).host)
  })
})

describe("token storage", () => {
  beforeEach(() => window.localStorage.clear())

  it("stores and clears the bearer token", () => {
    setToken("abc")
    expect(getToken()).toBe("abc")
    setToken(null)
    expect(getToken()).toBeNull()
  })
})

describe("api client", () => {
  beforeEach(() => window.localStorage.clear())
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it("adds the bearer token and parses JSON", async () => {
    setToken("abc")
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ ok: true }),
    })
    vi.stubGlobal("fetch", fetchMock)

    const result = await api<{ ok: boolean }>("/x")
    expect(result).toEqual({ ok: true })

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe(`${API_URL}/x`)
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer abc")
  })

  it("sets a JSON content type for request bodies", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({}),
    })
    vi.stubGlobal("fetch", fetchMock)

    await api("/x", { method: "POST", body: JSON.stringify({ a: 1 }) })
    const [, init] = fetchMock.mock.calls[0]
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json")
  })

  it("surfaces the backend error detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 400,
        statusText: "Bad Request",
        json: async () => ({ detail: "nope" }),
      }),
    )

    await expect(api("/x")).rejects.toThrow("400 nope")
  })

  it("returns undefined for 204 responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, status: 204, json: async () => null }),
    )
    await expect(api("/x")).resolves.toBeUndefined()
  })
})
