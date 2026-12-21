"use client";

import { useRouter } from "next/navigation";
import { Topbar } from "@/components/shell";
import { useAuth } from "@/lib/auth";
import { SectionCard } from "@/components/common";

export default function SettingsPage() {
  const router = useRouter();
  const { user, logout } = useAuth();

  return (
    <div>
      <Topbar eyebrow="Account" title="Settings" subtitle="Manage your profile and session." />
      <div className="ws-settings">
        <SectionCard title="Profile"><span aria-hidden className="ws-profile-mark">{user?.name?.slice(0,1).toUpperCase()}</span>
          <div className="grid gap-2 text-sm">
            <div className="flex justify-between border-b border-slate-100 py-2"><span className="text-slate-500">Name</span><span className="font-medium">{user?.name}</span></div>
            <div className="flex justify-between py-2"><span className="text-slate-500">Email</span><span className="font-medium">{user?.email}</span></div>
          </div>
        </SectionCard>
        <SectionCard title="Session">
          <p className="mb-3 text-sm text-slate-500">End this workspace session on this device.</p>
          <button
            onClick={() => void logout().then(() => router.replace("/login"))}
            className="rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
          >
            Logout
          </button>
        </SectionCard>
        <SectionCard title="API connection">
          <p className="text-sm text-slate-500">API endpoint: <span className="font-mono">{process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}</span></p>
          <p className="mt-1 text-sm text-slate-500"><a className="underline" href={`${(process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "")}/docs`} target="_blank" rel="noreferrer">Open API documentation ↗</a></p>
        </SectionCard>
      </div>
    </div>
  );
}
