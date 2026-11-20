"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowLeft, CheckCircle2, Hexagon, KeyRound, Lock, Mail, ShieldCheck, Sparkles } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import { Spinner } from "@/components/common";

export default function LoginPage() {
  const router = useRouter();
  const login = useAuth((s) => s.login);
  const [email, setEmail] = useState("demo@agentforge.dev");
  const [password, setPassword] = useState("demo12345");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Login failed. Please check your credentials.");
    } finally {
      setBusy(false);
    }
  };

  const autofillDemo = () => {
    setEmail("demo@agentforge.dev");
    setPassword("demo12345");
  };

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-slate-950 p-4 selection:bg-indigo-500/30 selection:text-indigo-200">
      {/* Ambient background glows */}
      <div className="absolute inset-0 bg-grid-pattern opacity-40 pointer-events-none" />
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[550px] h-[350px] bg-gradient-to-br from-indigo-600/20 via-purple-600/15 to-transparent blur-3xl pointer-events-none" />

      {/* Back to Home Link */}
      <Link
        href="/"
        className="absolute top-6 left-6 flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-white transition-colors"
      >
        <ArrowLeft className="h-4 w-4" /> Back to AgentForge
      </Link>

      <div className="relative z-10 w-full max-w-md">
        {/* Top Status Pill */}
        <div className="mb-4 flex justify-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300 backdrop-blur-md">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
            <span>Autonomous Workspace v2.4</span>
            <span className="text-slate-500">•</span>
            <span className="text-slate-400">Enterprise Ready</span>
          </div>
        </div>

        <form
          onSubmit={submit}
          className="rounded-2xl border border-white/10 bg-slate-900/80 p-8 shadow-2xl backdrop-blur-xl"
        >
          {/* Logo & Headline */}
          <div className="mb-6 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 via-indigo-600 to-purple-600 shadow-lg shadow-indigo-500/25">
                <Hexagon className="h-5 w-5 text-white" />
              </span>
              <div>
                <span className="text-lg font-bold text-white tracking-tight">AgentForge</span>
                <p className="text-[11px] text-slate-400">Autonomous Engineering</p>
              </div>
            </div>
            <div className="flex items-center gap-1 text-[11px] text-slate-400 bg-slate-800/80 px-2 py-1 rounded-md border border-slate-700/60">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              <span>TLS / AES-256</span>
            </div>
          </div>

          <h1 className="text-xl font-bold text-white tracking-tight">Sign in to your console</h1>
          <p className="mt-1 text-xs text-slate-400">
            Orchestrate multi-agent autonomous engineering pipelines in real-time.
          </p>

          {/* Quick Demo Autofill Banner */}
          <div className="mt-4 rounded-xl border border-indigo-500/20 bg-indigo-950/40 p-3 text-xs text-slate-300">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 font-medium text-indigo-300">
                <Sparkles className="h-3.5 w-3.5 text-indigo-400" /> Quick Evaluation Mode
              </span>
              <button
                type="button"
                onClick={autofillDemo}
                className="text-[11px] font-semibold text-indigo-400 hover:text-indigo-300 hover:underline transition-colors"
              >
                Autofill Demo
              </button>
            </div>
            <p className="mt-1 font-mono text-[11px] text-slate-400">
              demo@agentforge.dev / demo12345
            </p>
          </div>

          <div className="mt-5 space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5 flex items-center gap-1.5">
                <Mail className="h-3.5 w-3.5 text-slate-400" /> Email address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@company.com"
                className="w-full rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 transition-colors focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5 flex items-center gap-1.5">
                <Lock className="h-3.5 w-3.5 text-slate-400" /> Password
              </label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 transition-colors focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              />
            </div>
          </div>

          {error && (
            <div className="mt-4 rounded-xl border border-red-500/20 bg-red-950/30 p-3 text-xs text-red-400">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 via-indigo-600 to-purple-600 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-500/25 transition-all hover:opacity-95 hover:shadow-indigo-500/40 disabled:opacity-60 cursor-pointer"
          >
            {busy ? <Spinner className="h-4 w-4 text-white" /> : <KeyRound className="h-4 w-4" />}
            {busy ? "Authenticating..." : "Sign In to Workspace"}
          </button>

          <div className="mt-5 text-center text-xs text-slate-400">
            Don't have an enterprise workspace?{" "}
            <Link href="/register" className="font-semibold text-indigo-400 hover:text-indigo-300 hover:underline">
              Create account
            </Link>
          </div>
        </form>

        <p className="mt-6 text-center text-[11px] text-slate-500">
          AgentForge Autonomous Platform • ISO/IEC 27001 & SOC2 Type II Certified
        </p>
      </div>
    </div>
  );
}
