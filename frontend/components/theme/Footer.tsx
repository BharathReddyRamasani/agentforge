"use client";

import { ArrowRight, Github, Twitter, Linkedin } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Logo } from "./Bits";
import { Card } from "./Card";

export function Footer() {
  const [email, setEmail] = useState("");
  const [subscribed, setSubscribed] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (email) {
      setSubscribed(true);
    }
  };

  return (
    <footer className="mt-2.5">
      <Card tone="night" className="p-8 sm:p-12 lg:p-16">
        <div className="grid gap-12 lg:grid-cols-[1.5fr_1fr]">
          <div className="flex flex-col justify-between gap-10">
            <div>
              <Logo light={true} className="mb-6" />
              <p className="max-w-md text-base text-neutral-400 leading-relaxed">
                AgentForge is the autonomous AI software foundry. Transforming natural language
                specifications into validated interactive prototypes and production-tested, containerized
                systems through multi-agent swarm engineering.
              </p>
            </div>

            <div className="flex flex-wrap gap-8 text-sm text-neutral-400">
              <div>
                <p className="caps mb-2 text-white font-semibold">Engine</p>
                <p>FastAPI + Next.js 15</p>
                <p>14 Autonomous Agents</p>
                <p>Multi-Agent Swarm Orchestrator</p>
              </div>
              <div>
                <p className="caps mb-2 text-white font-semibold">Prototypes</p>
                <p>ML Prediction Studio</p>
                <p>GenAI & RAG Inspector</p>
                <p>Computer Vision Canvas</p>
                <p>Automation DAG Runner</p>
              </div>
            </div>
          </div>

          <div className="flex flex-col justify-between gap-8">
            <div>
              <p className="display text-2xl uppercase text-white mb-2">Stay Updated</p>
              <p className="text-sm text-neutral-400 mb-6">
                Receive weekly foundry releases, newly benchmarked LLM guardrails, and autonomous agent patterns.
              </p>

              {subscribed ? (
                <p className="text-violet-light font-medium text-sm">
                  ✓ You are subscribed to AgentForge Foundry Notes.
                </p>
              ) : (
                <form onSubmit={handleSubmit} className="flex gap-2">
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="engineer@company.com"
                    required
                    className="flex-1 rounded-full border border-white/20 bg-white/5 px-5 py-3 text-sm text-white placeholder-neutral-500 focus:border-violet focus:outline-none"
                  />
                  <button
                    type="submit"
                    className="flex h-11 w-11 items-center justify-center rounded-full bg-violet text-white hover:bg-violet-deep transition"
                    aria-label="Subscribe"
                  >
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </form>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-white/10 pt-8 text-xs text-neutral-400">
              <p>© {new Date().getFullYear()} AgentForge Inc. Universal Autonomous Software Foundry.</p>
              <div className="flex items-center gap-6">
                <Link href="/templates" className="hover:text-white transition">
                  Templates
                </Link>
                <Link href="/dashboard" className="hover:text-white transition">
                  Dashboard
                </Link>
                <Link href="/projects/new" className="hover:text-white transition">
                  New Project
                </Link>
              </div>
            </div>
          </div>
        </div>
      </Card>
    </footer>
  );
}
