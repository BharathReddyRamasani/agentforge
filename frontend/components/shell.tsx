"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Download,
  ChevronRight,
  FolderKanban,
  Plus,
  LayoutDashboard,
  LayoutTemplate,
  LogOut,
  Mail,
  Menu,
  Search,
  Settings,
  X,
} from "lucide-react";
import { Mark } from "./Mark";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/lib/auth";
import type { FormEvent } from "react";

const NAV = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderKanban },

  { href: "/templates", label: "Templates", icon: LayoutTemplate },
  { href: "/downloads", label: "Downloads", icon: Download },
];

function Brand() {
  return (
    <Link href="/dashboard" className="ws-brand"><Mark/>AgentForge</Link>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const initials = (user?.name ?? "U").split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();

  const drawer = useRef<HTMLDialogElement>(null);
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    const element = drawer.current;
    if (!open || !element) return;
    const desktop = window.matchMedia("(min-width: 1024px)");
    const dismiss = () => setOpen(false);
    desktop.addEventListener("change", dismiss);
    element.showModal();
    return () => {
      desktop.removeEventListener("change", dismiss);
      element.close();
    };
  }, [open]);

  const nav = (
    <div className="ws-rail flex h-full flex-col text-slate-200">
      <div className="px-4 pb-7 pt-5"><Brand /></div>
      <Link className="ws-new" aria-current={pathname === "/projects/new" ? "page" : undefined} href="/projects/new" onClick={() => setOpen(false)}><Plus size={17}/>New project</Link>
      <div className="px-5 pb-2 text-[10px] font-semibold uppercase tracking-[.18em] text-slate-600">Workspace</div>
      <nav aria-label="Workspace navigation" className="flex-1 space-y-1 px-3">
        {NAV.map((item) => {
          const active = pathname === item.href || (item.href === "/projects" && /^\/projects\/\d+/.test(pathname));
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setOpen(false)}
              aria-current={active ? "page" : undefined}
              className={cn(
                "group flex items-center gap-3 rounded-lg border px-3 py-2.5 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-light",
                active
                  ? "border-violet-300/15 bg-violet-400/10 text-white"
                  : "border-transparent text-slate-400 hover:border-white/5 hover:bg-white/[.04] hover:text-slate-100",
              )}
            >
              <item.icon className={cn("size-4", active ? "text-violet-200" : "text-slate-500 group-hover:text-slate-300")} aria-hidden />
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="mx-4 my-4 border-t border-white/[.07]" />
      <div className="space-y-1 px-3 pb-4">
        <Link href="/settings" onClick={() => setOpen(false)} aria-current={pathname === "/settings" ? "page" : undefined} className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] text-slate-400 transition hover:bg-white/[.04] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-light">
          <Settings className="size-4 text-slate-500" aria-hidden /> Settings
        </Link>
        <a href="mailto:foundry@agentforge.dev?subject=AgentForge%20support" className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] text-slate-400 transition hover:bg-white/[.04] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-light">
          <Mail className="size-4 text-slate-500" aria-hidden /> Help &amp; support
        </a>
      </div>
      <div className="border-t border-white/[.07] p-4">
        <div className="flex items-center gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white/[.06] text-xs font-semibold text-white">{initials}</span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-slate-100">{user?.name ?? "Account"}</p>
            <p className="truncate text-[11px] text-slate-500">{user?.email}</p>
          </div>
          <button
            type="button"
            aria-label="Sign out"
            title="Sign out"
            onClick={() => void logout().then(() => router.replace("/login"))}
            className="rounded-lg p-2 text-slate-500 transition hover:bg-white/[.06] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-light"
          >
            <LogOut className="size-4" aria-hidden />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={open ? "Close navigation" : "Open navigation"}
        aria-expanded={open}
        aria-controls="mobile-workspace-navigation"
        className="fixed left-3 top-3 z-40 flex size-10 items-center justify-center rounded-lg border border-white/10 bg-[#191b2b] text-white shadow-lg lg:hidden"
      >
        {open ? <X className="size-5" /> : <Menu className="size-5" />}
      </button>
      <aside className="hidden w-[248px] shrink-0 border-r border-white/[.06] lg:fixed lg:inset-y-0 lg:left-0 lg:block lg:w-[248px]">{nav}</aside>
      <dialog ref={drawer} id="mobile-workspace-navigation" aria-label="Workspace navigation"
        onCancel={() => setOpen(false)}
        onClick={event => { if (event.target === event.currentTarget) setOpen(false); }}
        className="fixed inset-0 m-0 h-dvh max-h-none w-full max-w-none bg-transparent backdrop:bg-black/70 backdrop:backdrop-blur-sm">
        <aside className="relative h-full w-[min(86vw,300px)] border-r border-white/10 shadow-2xl">
          <button type="button" aria-label="Close navigation" onClick={() => setOpen(false)} className="absolute left-3 top-4 grid size-10 place-items-center rounded-lg text-white hover:bg-white/10"><X size={19}/></button>
          {nav}
        </aside>
      </dialog>
    </>
  );
}

export function WorkspaceBar() {
  const pathname = usePathname();
  const current = NAV.find(item => item.href === pathname)?.label ?? (pathname === "/projects/new" ? "New project" : pathname === "/settings" ? "Settings" : "Project");
  const { user } = useAuth();
  const router = useRouter();
  const searchBox = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const focusSearch = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchBox.current?.select();
      }
    };
    window.addEventListener("keydown", focusSearch);
    return () => window.removeEventListener("keydown", focusSearch);
  }, []);
  const [search, setSearch] = useState("");
  const submitSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    router.push(search.trim() ? `/projects?search=${encodeURIComponent(search.trim())}` : "/projects");
  };

  return (
    <div className="ws-bar"><div className="ws-crumb"><Link href="/dashboard">Workspace</Link><ChevronRight aria-hidden size={14}/>{current === "Project" && <><Link href="/projects">Projects</Link><ChevronRight aria-hidden size={14}/></>}<strong>{current}</strong></div>
      <div className="flex w-full items-center gap-3 sm:w-auto">
        <form onSubmit={submitSearch} role="search" className="relative min-w-0 flex-1 sm:w-[240px] sm:flex-none">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" aria-hidden />
          <input ref={searchBox} aria-keyshortcuts="Control+k Meta+k" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search projects" aria-label="Search projects" className="h-10 w-full rounded-lg border border-white/[.09] bg-white/[.035] pl-9 pr-3 text-xs text-slate-100 outline-none transition placeholder:text-slate-600 focus:border-violet-300/50 focus:bg-white/[.06] focus:ring-2 focus:ring-violet-400/15" />
          {!search && <kbd aria-hidden>Ctrl K</kbd>}
        </form>
        <Link href="/settings" aria-label={`Account settings for ${user?.name ?? "user"}`} className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white/[.06] text-xs font-semibold text-slate-100 transition hover:border-violet-200/30 hover:bg-violet-300/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-light">
          {(user?.name ?? "U")[0].toUpperCase()}
        </Link>
      </div>
    </div>
  );
}

export function Topbar({ title, subtitle, eyebrow }: { title: string; subtitle?: string; eyebrow?: string }) {
  return <header className="ws-heading"><div>{eyebrow && <p>{eyebrow}</p>}<h1>{title}</h1>{subtitle && <div className="ws-subtitle">{subtitle}</div>}</div></header>;
}
