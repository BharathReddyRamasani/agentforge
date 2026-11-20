import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AgentForge — Autonomous AI Software Foundry & Swarm Engineering",
  description:
    "The autonomous AI CTO and multi-agent software engineering platform. Turn natural language requirements into interactive prototypes and tested, containerized full-stack systems.",
  icons: {
    icon: "/favicon.ico",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark scroll-smooth">
      <body className="font-sans min-h-screen bg-slate-950 text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
