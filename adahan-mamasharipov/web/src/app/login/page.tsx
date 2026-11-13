"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest, saveSession } from "@/lib/api";
import type { MembershipOut, Role, TokenResponse } from "@/lib/types";

const HOME_BY_ROLE: Record<Exclude<Role, "TECHNICIAN">, string> = {
  CUSTOMER: "/customer",
  DISPATCHER: "/dispatcher",
  ORG_ADMIN: "/admin",
};

const ROLE_LABEL: Record<Role, string> = {
  CUSTOMER: "Customer",
  DISPATCHER: "Dispatcher",
  ORG_ADMIN: "Organization admin",
  TECHNICIAN: "Technician",
};

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<TokenResponse | null>(null);

  const enter = (token: string, membership: MembershipOut) => {
    if (membership.role === "TECHNICIAN") {
      setError("Technicians use the FixFlow Android app; the web console is for customers and staff.");
      return;
    }
    saveSession(token, membership);
    router.push(HOME_BY_ROLE[membership.role]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setSession(null);

    try {
      const data = await apiRequest<TokenResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      if (data.memberships.length === 0) {
        setError("This account is not a member of any organization.");
      } else if (data.memberships.length === 1) {
        enter(data.access_token, data.memberships[0]);
      } else {
        // Several memberships: the organization must be chosen explicitly (ROLE-02).
        setSession(data);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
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
        </div>

        {error && (
          <div role="alert" className="mb-4 p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-600">
            {error}
          </div>
        )}

        {session ? (
          <div className="space-y-3">
            <p className="text-sm text-slate-600">Choose the organization to work in:</p>
            {session.memberships.map((m) => (
              <button
                key={m.membership_id}
                type="button"
                onClick={() => enter(session.access_token, m)}
                className="w-full text-left px-4 py-3 border border-slate-200 rounded-lg hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <span className="block font-medium text-slate-900">{m.organization_name}</span>
                <span className="block text-xs text-slate-500">{ROLE_LABEL[m.role]}</span>
              </button>
            ))}
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1" htmlFor="email">
                Email address
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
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
                autoComplete="current-password"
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
        )}
      </div>
    </div>
  );
}
