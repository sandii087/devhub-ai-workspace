export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "https://devhub-ai-workspace.onrender.com"

export const API_HOST = new URL(API_URL).host

export function getToken(): string | null {
  if (typeof window === "undefined") return null
  return window.localStorage.getItem("devhub_token")
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return
  if (token) window.localStorage.setItem("devhub_token", token)
  else window.localStorage.removeItem("devhub_token")
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) }
  if (token) headers["Authorization"] = `Bearer ${token}`
  if (init.body && !headers["Content-Type"]) headers["Content-Type"] = "application/json"

  const res = await fetch(`${API_URL}${path}`, { ...init, headers })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const j = await res.json()
      detail = j.detail || JSON.stringify(j)
    } catch {}
    throw new Error(`${res.status} ${detail}`)
  }
  if (res.status === 204) return undefined as T
  return res.json()
}

export async function backendHealth(): Promise<{ status: string }> {
  const res = await fetch(`${API_URL}/health`)
  if (!res.ok) throw new Error(`Backend unhealthy: ${res.status}`)
  return res.json()
}

async function formAuth(path: string, username: string, password: string) {
  const body = new URLSearchParams({ username, password })
  const data = await api<{ access_token: string; user: any }>(path, {
    method: "POST",
    body,
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  })
  setToken(data.access_token)
  return data
}

export const login = (username: string, password: string) =>
  formAuth("/api/auth/login", username, password)

export const register = (username: string, password: string) =>
  formAuth("/api/auth/register", username, password)
