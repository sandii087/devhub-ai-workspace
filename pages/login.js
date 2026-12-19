import type { ReactNode } from "react"
import { useState } from "react"
import { useRouter } from "next/router"
import { useForm } from "react-hook-form"
import { z } from "zod"

const loginSchema = z.object({
  username: z.string().min(1),
  password: z.string().min(1),
})

export default function LoginPage() {
  const router = useRouter()
  const { register, handleSubmit, watch, error } = useForm()
  const [loading, setLoading] = useState(false)
  const defaultValues = { username: "", password: "" }
  const onSubmit = async (data) => {
    setLoading(true)
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      })
      const result = await res.json()
      if (res.ok) {
        localStorage.setItem("devhub_token", result.access_token)
        router.push("/workspaces")
      } else {
        alert(result.detail || "Login failed")
      }
    } catch (e) {
      alert("Connection error")
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="min-h-screen bg-background p-8 flex items-center justify-center">
      <div className="bg-card border rounded-xl p-8 max-w-md w-full shadow-xl">
        <h2 className="text-2xl font-bold mb-6 text-center">
          DevHub AI Login
        </h2>
        {error?.message && <p className="text-red-500 mb-4">{error.message}</p>}
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div>
            <label className="block text-sm font-medium mb-2">
              Username
            </label>
            <input
              {...register("username")}
              type="text"
              name="username"
              className="w-full border rounded px-3 py-2 focus:outline-none focus:ring-2 focus:ring-accent"
              defaultValue={watch("username")}
            />
            {error?.username && <p className="text-xs text-red-500">{error.username.message}</p>}
          </div>
          <div>
            <label className="block text-sm font-medium mb-2">
              Password
            </label>
            <input
              {...register("password")}
              type="password"
              name="password"
              className="w-full border rounded px-3 py-2 focus:outline-none focus:ring-2 focus:ring-accent"
              defaultValue={watch("password")}
            />
            {error?.password && <p className="text-xs text-red-500">{error.password.message}</p>}
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full bg-accent text-white py-2 rounded font-medium hover:bg-accent/90 transition-colors"
          >
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>
        <p className="text-center text-sm mt-4">
          Don't have an account?{" "}
          <a href="/register" className="text-accent underline hover:text-accent/90">
            Register
          </a>
        </p>
      </div>
    </main>
  )
}
