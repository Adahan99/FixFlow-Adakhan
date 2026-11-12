"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("dispatcher@fixflow.com");
  const [password, setPassword] = useState("Password123!");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      const data = await apiRequest<{
        access_token: string;
        active_organization_id: string;
        role: string;
      }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });

      localStorage.setItem("token", data.access_token);
      if (data.active_organization_id) {
        localStorage.setItem("org_id", data.active_organization_id);
      }
      if (data.role) {
        localStorage.setItem("role", data.role);
      }

      // Route by role
      if (data.role === "CUSTOMER") router.push("/customer");
      else if (data.role === "ADMIN") router.push("/admin");
      else router.push("/dispatcher");
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("An unknown error occurred during login");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4">
      <div className="max-w-md w-full bg-white p-8 rounded-xl shadow-sm border border-slate-200">
        <div className="text-center mb-6">
          <div className="w-10 h-10 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold text-2xl mx-auto mb-2">
            F
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Sign in to FixFlow</h1>
          <p className="text-sm text-slate-500 mt-1">Select an account or enter credentials</p>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-600">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1" htmlFor="email">
              Email address
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1" htmlFor="password">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 bg-indigo-600 hover:bg-indigo-700 text-white font-medium rounded-lg transition disabled:opacity-50"
          >
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="mt-6 pt-4 border-t text-xs text-slate-500 space-y-1">
          <p className="font-semibold text-slate-600">Demo Accounts (Password: Password123!):</p>
          <div className="flex flex-wrap gap-2 pt-1">
            <button
              onClick={() => setEmail("customer@fixflow.com")}
              className="px-2 py-1 bg-slate-100 hover:bg-slate-200 rounded text-slate-700"
            >
              Customer
            </button>
            <button
              onClick={() => setEmail("dispatcher@fixflow.com")}
              className="px-2 py-1 bg-slate-100 hover:bg-slate-200 rounded text-slate-700"
            >
              Dispatcher
            </button>
            <button
              onClick={() => setEmail("admin@fixflow.com")}
              className="px-2 py-1 bg-slate-100 hover:bg-slate-200 rounded text-slate-700"
            >
              Admin
            </button>
            <button
              onClick={() => setEmail("cross@fixflow.com")}
              className="px-2 py-1 bg-slate-100 hover:bg-slate-200 rounded text-slate-700"
            >
              Cross-Org
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

