"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/context/AuthContext";
import { ArrowRight, Loader2, FlaskConical } from "lucide-react";

// Set only on the public demo build. Next.js inlines NEXT_PUBLIC_* values at build time.
const DEMO_EMAIL = process.env.NEXT_PUBLIC_DEMO_EMAIL;
const DEMO_PASSWORD = process.env.NEXT_PUBLIC_DEMO_PASSWORD;
// The other two logins of the same demo family (created by scripts/seed_demo.py).
const DEMO_PARTNER_EMAIL = "demo.partner@example.com";
const DEMO_FAMILY_EMAIL = "demo.family@example.com";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      await login(email.trim(), password);
      router.push("/");
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to sign in. Please verify your credentials.",
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex-1 flex flex-col justify-center px-6 py-12">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <div className="mx-auto h-10 w-10 rounded-xl bg-emerald-600 flex items-center justify-center text-white font-bold text-lg">
          M
        </div>
        <h1 className="mt-3 text-2xl font-semibold">Welcome back</h1>
        <p className="mt-1 text-sm text-gray-500">
          Bills and loans in one place
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md">
        {DEMO_EMAIL && DEMO_PASSWORD && (
          <div
            data-testid="demo-panel"
            className="mb-4 p-4 bg-emerald-50 border border-emerald-100 rounded-2xl text-sm text-emerald-900"
          >
            <div className="flex items-center gap-2 font-semibold mb-1">
              <FlaskConical className="h-4 w-4" />
              <span>Try the demo</span>
            </div>
            <p className="mb-3">
              One family. Family shows the shared bills. Person 1 and Person 2 also
              have private ones. No real money moves.
            </p>
            <div className="grid grid-cols-3 gap-2">
              {[
                ["Family", DEMO_FAMILY_EMAIL],
                ["Person 1", DEMO_EMAIL],
                ["Person 2", DEMO_PARTNER_EMAIL],
              ].map(([label, demoEmail]) => (
                <button
                  key={label}
                  type="button"
                  onClick={() => {
                    setEmail(demoEmail);
                    setPassword(DEMO_PASSWORD);
                  }}
                  className="py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-medium rounded-lg transition"
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="bg-white px-6 py-6 border border-gray-100 shadow-sm rounded-2xl">
          <form className="space-y-4" onSubmit={handleSubmit}>
            {error && (
              <div className="p-3 text-sm bg-rose-50 text-rose-700 rounded-xl">
                {error}
              </div>
            )}

            <div>
              <label className="block text-sm text-gray-700">
                Email address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="mt-1 w-full px-3.5 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/30 focus:border-emerald-500 transition"
              />
            </div>

            <div>
              <label className="block text-sm text-gray-700">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="mt-1 w-full px-3.5 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/30 focus:border-emerald-500 transition"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 py-3 px-4 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium rounded-xl transition disabled:opacity-60"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Signing in...</span>
                </>
              ) : (
                <>
                  <span>Sign in</span>
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>

          <div className="mt-6 text-center text-sm text-gray-500">
            Don&apos;t have an account?{" "}
            <Link
              href="/register"
              className="font-medium text-emerald-700 hover:underline"
            >
              Create an account
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
