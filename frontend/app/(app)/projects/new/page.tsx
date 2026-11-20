"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Stepper } from "@/components/ui";
import { getToken } from "@/lib/auth";
import { ApiError, api } from "@/lib/api";
import { Spinner } from "@/components/common";
import { Sparkles, ArrowRight, Layers } from "lucide-react";

const EXAMPLES: Record<string, { name: string; prompt: string }> = {
  "E-Commerce": {
    name: "ShopEase E-Commerce Platform",
    prompt:
      "Build a modern e-commerce platform with product catalog, search, category filters, live shopping cart, checkout with COD/Card options, order confirmation, customer dashboard with status tracking, and admin product/order CRUD.",
  },
  "Machine Learning": {
    name: "PredictX ML Valuation Studio",
    prompt:
      "Build a Machine Learning valuation studio using XGBoost and Scikit-learn with live interactive feature sliders, loss curve convergence telemetry, preloaded training data, and real-time client inference calculator.",
  },
  "Generative AI & RAG": {
    name: "DocuSense Vector RAG Assistant",
    prompt:
      "Develop an enterprise Generative AI and Vector RAG assistant with Pinecone/pgvector retrieval, temperature controls, document chunking inspector, cosine similarity scores, and inline source citations.",
  },
  "Computer Vision": {
    name: "VisionInspect Defect Detection Studio",
    prompt:
      "Build a Computer Vision defect detection application with YOLOv8 object detection, interactive SVG bounding box overlays, confidence score slider, class filter tables, and real-time latency telemetry.",
  },
  "Automation DAG": {
    name: "FlowScale Workflow Orchestrator",
    prompt:
      "Design an enterprise workflow automation system with visual multi-node DAG runner, Celery background task streams, animated node execution states, and automated failure retries.",
  },
};

function NewProjectForm() {
  const router = useRouter();
  const search = useSearchParams();
  const preset = search.get("template");

  const [name, setName] = useState(
    preset && EXAMPLES[preset] ? EXAMPLES[preset].name : "ShopEase E-Commerce Platform"
  );
  const [description, setDescription] = useState(
    preset && EXAMPLES[preset]
      ? EXAMPLES[preset].prompt
      : EXAMPLES["E-Commerce"].prompt
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (typeof window !== "undefined") {
      const stored = sessionStorage.getItem("agentforge_initial_prompt");
      if (stored) {
        setDescription(stored);
        if (stored.toLowerCase().includes("machine learning") || stored.toLowerCase().includes("xgboost")) {
          setName("PredictX ML Studio");
        } else if (stored.toLowerCase().includes("rag") || stored.toLowerCase().includes("vector")) {
          setName("DocuSense RAG Assistant");
        } else if (stored.toLowerCase().includes("computer vision") || stored.toLowerCase().includes("defect")) {
          setName("VisionInspect Studio");
        } else if (stored.toLowerCase().includes("automation") || stored.toLowerCase().includes("dag")) {
          setName("FlowScale Orchestrator");
        }
        sessionStorage.removeItem("agentforge_initial_prompt");
      }
    }
  }, []);

  const submit = async () => {
    const token = getToken();
    if (!token || !name.trim() || description.trim().length < 10) {
      setError("Give your project a name and a requirement of at least 10 characters.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const project = await api.createProject(token, name.trim(), description.trim());
      await api.submitRequirement(token, project.id, description.trim());
      await api.analyze(token, project.id);
      router.replace(`/projects/${project.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to create project");
      setBusy(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto py-6">
      <Stepper status="CREATED" />
      <div className="mt-8 rounded-[30px] border border-line bg-white p-8 shadow-card">
        <div className="flex items-center gap-2 mb-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-violet-soft text-violet-deep">
            <Sparkles className="h-3.5 w-3.5" />
          </span>
          <span className="caps text-xs text-violet font-semibold tracking-wider">
            Autonomous Project Intake
          </span>
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-ink">Describe Your Software System</h1>
        <p className="mt-1 text-sm text-muted">
          Enter your software requirements in natural language. AgentForge classifies technical capabilities, designs architecture, validates an interactive prototype, and builds the full repository.
        </p>

        <label className="mt-6 block text-xs font-semibold uppercase tracking-wider text-muted">
          Project Name
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="mt-1.5 w-full rounded-2xl border border-line bg-soft px-4 py-3 text-sm text-ink placeholder-muted focus:border-violet focus:bg-white focus:outline-none transition"
            placeholder="e.g. ShopEase E-Commerce or PredictX ML Valuation"
          />
        </label>

        <label className="mt-5 block text-xs font-semibold uppercase tracking-wider text-muted">
          Software Requirements & Functional Scope
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={7}
            className="mt-1.5 w-full rounded-2xl border border-line bg-soft px-4 py-3 text-sm text-ink placeholder-muted focus:border-violet focus:bg-white focus:outline-none transition"
            placeholder="Describe features, user roles, data models, workflows, and AI/ML capabilities..."
          />
        </label>

        <div className="mt-5">
          <span className="caps text-xs text-muted block mb-2 font-semibold">
            Universal Presets (Traditional, ML, GenAI, CV, Automation):
          </span>
          <div className="flex flex-wrap items-center gap-2">
            {Object.entries(EXAMPLES).map(([k, v]) => (
              <button
                key={k}
                type="button"
                onClick={() => {
                  setName(v.name);
                  setDescription(v.prompt);
                }}
                className="rounded-full border border-line-strong bg-soft px-3.5 py-1.5 text-xs font-medium text-ink hover:border-violet hover:bg-violet-soft hover:text-violet-deep transition"
              >
                {k}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
            {error}
          </div>
        )}

        <div className="mt-8 flex items-center justify-between border-t border-line pt-6">
          <p className="text-xs text-muted">
            Phase 1 of 5: Requirements Analysis & Universal Classification
          </p>
          <button
            onClick={() => void submit()}
            disabled={busy}
            className="flex items-center gap-2 rounded-full bg-violet px-6 py-3 text-sm font-semibold text-white shadow-violet hover:bg-violet-deep disabled:opacity-50 transition active:scale-95"
          >
            {busy ? <Spinner className="text-white" /> : <ArrowRight className="h-4 w-4" />}
            Analyze Requirements →
          </button>
        </div>
      </div>
    </div>
  );
}

export default function NewProjectPage() {
  return (
    <Suspense>
      <NewProjectForm />
    </Suspense>
  );
}
