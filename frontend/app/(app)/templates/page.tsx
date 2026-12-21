"use client";

import Image from "next/image";
import Link from "next/link";
import { Topbar } from "@/components/shell";
import { ArrowRight, Sparkles, Brain, Eye, Workflow, ShoppingBag, Database } from "lucide-react";


const UNIVERSAL_TEMPLATES = [
  {
    name: "E-Commerce",
    image: "kite",
    category: "Full-Stack Web",
    icon: ShoppingBag,
    desc: "Starter brief for product discovery, a shopping cart, order placement, and inventory workflows.",
    stack: ["FastAPI", "Next.js 15", "PostgreSQL", "Tailwind CSS"],
    prototype: "Web Storefront + Cart + Admin Dashboard",
    req: "Build an e-commerce website where customers can browse products, manage a cart, place orders, view order history and admins manage inventory.",
  },
  {
    name: "Machine Learning",
    image: "aurora",
    category: "AI & Data Science",
    icon: Brain,
    desc: "Starter brief for a data-driven scoring or forecasting application with editable inputs and transparent results.",
    stack: ["Python", "XGBoost", "FastAPI", "DuckDB"],
    prototype: "Interactive ML Prediction Studio",
    req: "Build a Machine Learning valuation studio using XGBoost and Scikit-learn with live interactive feature sliders, loss curve convergence telemetry, preloaded training data, and real-time client inference calculator.",
  },
  {
    name: "Generative AI & RAG",
    image: "fold",
    category: "Generative AI",
    icon: Sparkles,
    desc: "Starter brief for retrieving information from a document collection with search and clear source references.",
    stack: ["LangChain", "pgvector", "FastAPI", "Next.js"],
    prototype: "RAG & Vector Retrieval Inspector",
    req: "Develop an enterprise Generative AI and Vector RAG assistant with Pinecone/pgvector retrieval, temperature controls, document chunking inspector, cosine similarity scores, and inline source citations.",
  },
  {
    name: "Computer Vision",
    image: "glass",
    category: "Computer Vision",
    icon: Eye,
    desc: "Starter brief for image review, detection results, confidence indicators, and result exploration.",
    stack: ["YOLOv8", "OpenCV", "FastAPI", "WebSockets"],
    prototype: "Live SVG Bounding Box Canvas",
    req: "Build a Computer Vision defect detection application with YOLOv8 object detection, interactive SVG bounding box overlays, confidence score slider, class filter tables, and real-time latency telemetry.",
  },
  {
    name: "Automation DAG",
    image: "meridian",
    category: "Automation & RPA",
    icon: Workflow,
    desc: "Starter brief for multi-step workflows, visible execution states, and understandable recovery paths.",
    stack: ["Celery", "Redis", "FastAPI", "Docker"],
    prototype: "Visual DAG Node Runner Studio",
    req: "Design an enterprise workflow automation system with visual multi-node DAG runner, Celery background task streams, animated node execution states, and automated failure retries.",
  },
  {
    name: "Enterprise API",
    image: "nocturne",
    category: "API & Backend",
    icon: Database,
    desc: "Starter brief for tenant-aware API endpoints, authentication, permission checks, limits, and API documentation.",
    stack: ["FastAPI", "PostgreSQL", "Pydantic v2", "Docker"],
    prototype: "Interactive API Console & Tester",
    req: "Build a high-performance RESTful API backend for multi-tenant data synchronization with JWT authentication, role permissions, rate limiting, and OpenAPI specs.",
  },
];

export default function TemplatesPage() {
  return (
    <div className="py-2">
      <Topbar
        eyebrow="Brief library" title="Project templates"
        subtitle="Choose a starting point, then adapt the brief to your users and their workflow."
      />

      <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {UNIVERSAL_TEMPLATES.map((t) => {
          const Icon = t.icon;
          return (
            <div
              key={t.name}
              className="ws-template flex flex-col justify-between rounded-[26px] border border-line bg-white p-6 hover:-translate-y-1 transition-all duration-300"
            >
              <div><div className="ws-cover"><Image src={`/images/${t.image}.webp`} alt="" fill sizes="(max-width: 768px) 100vw, 33vw"/></div>
                <div className="flex items-center justify-between mb-4">
                  <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-soft text-violet-deep">
                    <Icon className="h-6 w-6" />
                  </span>
                  <span className="caps text-[11px] font-semibold text-violet-200 bg-violet-400/10 px-3 py-1 rounded-full border border-violet-light/30">
                    {t.category}
                  </span>
                </div>

                <h3 className="text-xl font-bold tracking-tight text-ink">{t.name}</h3>
                <p className="mt-2 text-sm text-muted leading-relaxed">{t.desc}</p>


              </div>

              <div className="mt-6 border-t border-line pt-4">
                <Link
                  href={`/projects/new?template=${encodeURIComponent(t.name)}`}
                  className="flex items-center justify-center gap-2 w-full rounded-full bg-ink px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-violet transition-colors"
                >
                  Use prompt starter
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
