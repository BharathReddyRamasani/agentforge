"use client";

import Link from "next/link";
import { Topbar } from "@/components/shell";
import { ArrowRight, Sparkles, Brain, Cpu, Eye, Workflow, ShoppingBag, Database } from "lucide-react";
import { Badge } from "@/components/theme/Bits";

const UNIVERSAL_TEMPLATES = [
  {
    name: "E-Commerce",
    category: "Full-Stack Web",
    icon: ShoppingBag,
    desc: "ShopEase platform with catalog, category filters, interactive shopping cart, checkout with payment options, and admin product/order management.",
    stack: ["FastAPI", "Next.js 15", "PostgreSQL", "Tailwind CSS"],
    prototype: "Web Storefront + Cart + Admin Dashboard",
    req: "Build an e-commerce website where customers can browse products, manage a cart, place orders, view order history and admins manage inventory.",
  },
  {
    name: "Machine Learning",
    category: "AI & Data Science",
    icon: Brain,
    desc: "PredictX real estate & asset valuation studio with live feature sliders, loss curve convergence, Scikit-learn/XGBoost, and client inference calculator.",
    stack: ["Python", "XGBoost", "FastAPI", "DuckDB"],
    prototype: "Interactive ML Prediction Studio",
    req: "Build a Machine Learning valuation studio using XGBoost and Scikit-learn with live interactive feature sliders, loss curve convergence telemetry, preloaded training data, and real-time client inference calculator.",
  },
  {
    name: "Generative AI & RAG",
    category: "Generative AI",
    icon: Sparkles,
    desc: "DocuSense enterprise vector assistant with Pinecone/pgvector semantic search, temperature sliders, document chunk inspector, and citation viewer.",
    stack: ["LangChain", "pgvector", "FastAPI", "Next.js"],
    prototype: "RAG & Vector Retrieval Inspector",
    req: "Develop an enterprise Generative AI and Vector RAG assistant with Pinecone/pgvector retrieval, temperature controls, document chunking inspector, cosine similarity scores, and inline source citations.",
  },
  {
    name: "Computer Vision",
    category: "Computer Vision",
    icon: Eye,
    desc: "VisionInspect defect detection system with YOLOv8 object detection, interactive SVG bounding box overlays, confidence score slider, and latency metrics.",
    stack: ["YOLOv8", "OpenCV", "FastAPI", "WebSockets"],
    prototype: "Live SVG Bounding Box Canvas",
    req: "Build a Computer Vision defect detection application with YOLOv8 object detection, interactive SVG bounding box overlays, confidence score slider, class filter tables, and real-time latency telemetry.",
  },
  {
    name: "Automation DAG",
    category: "Automation & RPA",
    icon: Workflow,
    desc: "FlowScale visual DAG workflow runner with Celery async task distribution, animated node states (Trigger → Transform → Inference → Action), and live execution streams.",
    stack: ["Celery", "Redis", "FastAPI", "Docker"],
    prototype: "Visual DAG Node Runner Studio",
    req: "Design an enterprise workflow automation system with visual multi-node DAG runner, Celery background task streams, animated node execution states, and automated failure retries.",
  },
  {
    name: "Enterprise API",
    category: "API & Backend",
    icon: Database,
    desc: "High-throughput microservice backend with interactive endpoint tester, Pydantic schema validation, JWT auth, and OpenAPI documentation.",
    stack: ["FastAPI", "PostgreSQL", "Pydantic v2", "Docker"],
    prototype: "Interactive API Console & Tester",
    req: "Build a high-performance RESTful API backend for multi-tenant data synchronization with JWT authentication, role permissions, rate limiting, and OpenAPI specs.",
  },
];

export default function TemplatesPage() {
  return (
    <div className="py-2">
      <Topbar
        title="Universal Architectural Templates"
        subtitle="Kickstart projects across Traditional Web, Machine Learning, GenAI RAG, Computer Vision, and Automation DAGs."
      />

      <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {UNIVERSAL_TEMPLATES.map((t) => {
          const Icon = t.icon;
          return (
            <div
              key={t.name}
              className="flex flex-col justify-between rounded-[26px] border border-line bg-white p-6 shadow-card hover:shadow-float hover:-translate-y-1 transition-all duration-300"
            >
              <div>
                <div className="flex items-center justify-between mb-4">
                  <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-soft text-violet-deep">
                    <Icon className="h-6 w-6" />
                  </span>
                  <span className="caps text-[11px] font-semibold text-violet bg-violet-soft/60 px-3 py-1 rounded-full border border-violet-light/30">
                    {t.category}
                  </span>
                </div>

                <h3 className="text-xl font-bold tracking-tight text-ink">{t.name}</h3>
                <p className="mt-2 text-sm text-muted leading-relaxed">{t.desc}</p>

                <div className="mt-4 rounded-xl bg-soft p-3 border border-line">
                  <p className="caps text-[10px] text-muted font-bold tracking-wider mb-1">
                    Prototype Component:
                  </p>
                  <p className="text-xs font-medium text-ink flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-violet" />
                    {t.prototype}
                  </p>
                </div>

                <div className="mt-4 flex flex-wrap gap-1.5">
                  {t.stack.map((s) => (
                    <Badge key={s} tone="neutral">
                      {s}
                    </Badge>
                  ))}
                </div>
              </div>

              <div className="mt-6 border-t border-line pt-4">
                <Link
                  href={`/projects/new?template=${encodeURIComponent(t.name)}`}
                  className="flex items-center justify-center gap-2 w-full rounded-full bg-ink px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-violet transition-colors"
                >
                  Use Template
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
