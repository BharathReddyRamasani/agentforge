"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import "./workspace.css";
import { Sidebar, WorkspaceBar } from "@/components/shell";
import { useAuth } from "@/lib/auth";
import { Spinner } from "@/components/common";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { initialized, token, init, sessionError } = useAuth();

  useEffect(() => {
    void init();
  }, [init]);

  useEffect(() => {
    if (initialized && !token) router.replace("/login");
  }, [initialized, token, router]);

  if (sessionError) return <main role="alert" className="mx-auto max-w-lg p-8 text-white"><h1>Connection interrupted</h1><p>{sessionError}</p><button className="mt-3 underline" onClick={()=>void init()}>Retry connection</button></main>;
  if (!initialized || !token) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#090b12]" role="status" aria-label="Loading workspace">
        <Spinner className="text-violet-300" />
      </div>
    );
  }

  return (
    <div className="workspace-canvas min-h-screen text-slate-100">
      <a className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-black focus:p-3" href="#workspace-main">Skip to workspace</a>
      <Sidebar />
      <main id="workspace-main" tabIndex={-1} className="relative min-h-screen min-w-0 lg:ml-[248px] lg:pt-0">
        <WorkspaceBar/>
        <div className="mx-auto w-full max-w-[1680px] px-4 pb-8 sm:px-7 sm:pb-10 lg:px-10 lg:py-9">
          {children}
        </div>
      </main>
    </div>
  );
}
