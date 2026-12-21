import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";

const geist = localFont({
  src: "../node_modules/next/dist/next-devtools/server/font/geist-latin.woff2",
  weight: "100 900", display: "swap",
});

export const metadata: Metadata = {
  title: "AgentForge — AI Software Engineering",
  description: "Describe your application, review a working prototype, and follow AI agents as they build and test your software.",
  icons: { icon: "/forge.svg" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en" className="dark">
    <body className={geist.className + " min-h-screen bg-[#07080d] text-slate-100 antialiased"}>{children}</body>
  </html>;
}