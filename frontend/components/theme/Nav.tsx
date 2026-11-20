"use client";

import { ArrowRight, ArrowUpRight, Menu, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Logo } from "./Bits";
import { ButtonLink } from "./Button";

export function Nav({ tone = "white" }: { tone?: "white" | "night" }) {
  const [open, setOpen] = useState(false);
  const light = tone === "night";

  const navItems = [
    { label: "Features", href: "#features" },
    { label: "14 Agents", href: "#agents" },
    { label: "Architecture", href: "#architecture" },
    { label: "Showcase", href: "#showcase" },
    { label: "Templates", href: "/templates" },
  ];

  return (
    <header className="relative z-20 flex h-16 items-center justify-between gap-4 px-2 sm:px-4">
      <Logo light={light} />

      <nav aria-label="Main navigation" className="hidden md:block">
        <ul className="flex items-center gap-7 lg:gap-10">
          {navItems.map((item) => (
            <li key={item.href}>
              <Link
                href={item.href}
                className={`caps text-[13px] font-semibold tracking-wider transition-colors hover:text-violet ${
                  light ? "text-white" : "text-ink"
                }`}
              >
                {item.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      <div className="flex items-center gap-3">
        <Link
          href="/login"
          className={`hidden sm:inline-flex caps text-xs font-semibold px-4 py-2 rounded-full border transition ${
            light
              ? "border-white/20 text-white hover:bg-white/10"
              : "border-line-strong text-ink hover:bg-soft"
          }`}
        >
          Login
        </Link>
        <ButtonLink
          href="/projects/new"
          variant="violet"
          size="sm"
          iconRight={<ArrowRight className="size-4" />}
        >
          Launch Foundry
        </ButtonLink>

        {/* Mobile menu button */}
        <button
          type="button"
          onClick={() => setOpen(!open)}
          className={`md:hidden flex h-10 w-10 items-center justify-center rounded-full border transition ${
            light
              ? "border-white/20 text-white hover:bg-white/10"
              : "border-line text-ink hover:bg-soft"
          }`}
          aria-label="Toggle navigation menu"
        >
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </div>

      {/* Mobile Drawer Overlay */}
      {open && (
        <div className="fixed inset-0 z-50 flex flex-col bg-night p-6 text-white md:hidden animate-in fade-in duration-200">
          <div className="flex items-center justify-between pb-6 border-b border-white/10">
            <Logo light={true} />
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="flex h-10 w-10 items-center justify-center rounded-full bg-white/10 text-white"
            >
              <X className="size-5" />
            </button>
          </div>
          <nav className="mt-8 flex-1">
            <ul className="flex flex-col gap-4">
              {navItems.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={() => setOpen(false)}
                    className="display flex items-center justify-between border-b border-white/10 py-4 text-3xl font-medium uppercase text-white hover:text-violet-light transition-colors"
                  >
                    <span>{item.label}</span>
                    <ArrowUpRight className="size-6 text-violet-light" />
                  </Link>
                </li>
              ))}
              <li>
                <Link
                  href="/dashboard"
                  onClick={() => setOpen(false)}
                  className="display flex items-center justify-between border-b border-white/10 py-4 text-3xl font-medium uppercase text-white hover:text-violet-light transition-colors"
                >
                  <span>Dashboard</span>
                  <ArrowUpRight className="size-6 text-violet-light" />
                </Link>
              </li>
            </ul>
          </nav>
          <div className="pt-6">
            <ButtonLink
              href="/projects/new"
              variant="violet"
              size="lg"
              className="w-full text-center"
              onClick={() => setOpen(false)}
            >
              Start New Project
            </ButtonLink>
          </div>
        </div>
      )}
    </header>
  );
}
