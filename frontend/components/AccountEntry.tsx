"use client";

import { Mark } from "./Mark";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ArrowUpRight, Eye, EyeOff } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import "./entry.css";

export function AccountEntry({ create = false }: { create?: boolean }) {
  const router = useRouter();
  const login = useAuth(s => s.login);
  const register = useAuth(s => s.register);
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const values = new FormData(event.currentTarget);
    const email = String(values.get("email")).trim();
    const password = String(values.get("password"));
    setError("");
    setBusy(true);
    try {
      if (create) await register(email, String(values.get("name")).trim(), password);
      else await login(email, password);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "We couldn’t reach your workspace. Please try again.");
      setBusy(false);
    }
  }
  return <main className={`entry ${create ? "entry-create" : "entry-return"}`}>
    <aside className="entry-story">
      <div className="entry-art" aria-hidden="true"/>
      <Link href="/" className="entry-brand"><Mark/>AgentForge</Link>
      <div className="entry-message"><p className="entry-label">{create ? "Prototype studio" : "Engineering workspace"}</p>
        <h2>{create ? <>Build your first <em>prototype.</em></> : <>Resume your <em>build.</em></>}</h2>
        <p>{create ? "Describe a workflow in your own words. Your agents turn it into a prototype you can test and refine." : "Return to your projects, review what changed, and choose the prototype your agents take into engineering."}</p>
      </div>
    </aside>
    <section className="entry-panel" aria-labelledby="entry-heading"><form method="post" onSubmit={submit}>
      <h1 id="entry-heading">{create ? "Create your account" : "Welcome back"}</h1>
      <p className="entry-subtitle">{create ? "Set up your workspace to start your first project." : "Sign in to your AgentForge workspace."}</p>
      {create && <label>Full name<input required name="name" autoComplete="name" placeholder="Your full name"/></label>}
      <label>Email address<input required type="email" name="email" autoComplete="email" placeholder="you@example.com"/></label>
      <label htmlFor="account-password">Password</label>
      <div className="entry-password"><input id="account-password" name="password" required minLength={create ? 8 : undefined} autoComplete={create ? "new-password" : "current-password"} type={visible ? "text" : "password"} aria-describedby={create ? "password-hint" : undefined}/><button type="button" onClick={()=>setVisible(!visible)} aria-label={visible ? "Hide password" : "Show password"}>{visible ? <EyeOff size={18}/> : <Eye size={18}/>}</button></div>
      {create && <small id="password-hint">Use at least 8 characters.</small>}
      {error && <p role="alert" className="entry-error">{error}</p>}
      <button type="submit" className="entry-submit" disabled={!ready || busy}>{busy ? "Please wait…" : create ? "Create account" : "Sign in"}<ArrowUpRight size={18}/></button>
      {!create && process.env.NODE_ENV === "development" && <button type="button" className="entry-demo" onClick={e=>{const fields=e.currentTarget.form!.elements; (fields.namedItem("email") as HTMLInputElement).value="demo@agentforge.dev"; (fields.namedItem("password") as HTMLInputElement).value="demo12345";}}>Use local demo account</button>}
      <p className="entry-switch">{create ? "Already have an account?" : "New to AgentForge?"} <Link href={create ? "/login" : "/register"}>{create ? "Sign in" : "Create an account"}</Link></p>
    </form></section>
  </main>;
}
