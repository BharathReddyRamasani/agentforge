"use client";
import { Topbar } from "@/components/shell";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { getToken } from "@/lib/auth";
import { ApiError, api } from "@/lib/api";
import { Spinner } from "@/components/common";
import { ArrowRight } from "lucide-react";

const EXAMPLES: Record<string, { name: string; prompt: string }> = {
  "Local tracker": {
    name: "Inventory tracker",
    prompt: "Build an inventory tracker with fields code, name, location",
  },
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
  "Enterprise API": {
    name: "Enterprise API Service",
    prompt:
      "Build a multi-tenant REST API for data synchronization with authentication, role-based permissions, rate limiting, validation, and OpenAPI documentation.",
  },
};

function NewProjectForm() {
  const router = useRouter();
  const search = useSearchParams();
  const preset = search.get("template");

  const [name, setName] = useState(
    preset && EXAMPLES[preset] ? EXAMPLES[preset].name : ""
  );
  const [description, setDescription] = useState(
    preset && EXAMPLES[preset]
      ? EXAMPLES[preset].prompt
      : ""
  );
  const [route, setRoute] = useState<Awaited<ReturnType<typeof api.capabilities>> | null>(null);
  const [busy, setBusy] = useState(false);
  const [savedId, setSavedId] = useState<number | null>(null);
  const [requirementSaved, setRequirementSaved] = useState(false);
  const [step, setStep] = useState("");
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

  const checkRoute = async () => {
    const token = getToken();
    if (!token) return;
    setError("");
    setBusy(true);
    setStep("Checking local support…");
    try {
      setRoute(await api.capabilities(token, description.trim()));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not check local support.");
    } finally {
      setBusy(false);
      setStep("");
    }
  };

  const submit = async () => {
    const token = getToken();
    if (!token || !name.trim() || description.trim().length < 10) {
      setError("Give your project a name and a requirement of at least 10 characters.");
      return;
    }
    if (Array.from(name.trim()).length > 200 || Array.from(description.trim()).length > 20000) {
      setError("Use up to 200 characters for the name and 20,000 characters for requirements.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      let id = savedId;
      if (id === null) {
        setStep("Creating project…");
        id = (await api.createProject(token, name.trim(), description.trim())).id;
        setSavedId(id);
      }
      if (!requirementSaved) {
        setStep("Saving requirement…");
        await api.submitRequirement(token, id, description.trim());
        setRequirementSaved(true);
      }
      setStep("Starting analysis…");
      await api.analyze(token, id);
      router.replace(`/projects/${id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to create project");
      setBusy(false);
    }
  };

  return (
    <div className="ws-intake">
      {busy && <p role="status" className="text-sm text-emerald-200">{step}</p>}
      <Topbar eyebrow="Project intake" title="Write your project brief" subtitle="Describe who will use the software, what they need to do, and how you’ll judge success."/>
      <div className="ws-brief rounded-xl border border-line bg-white p-5 sm:p-8">
        <label className="mt-6 block text-xs font-semibold uppercase tracking-wider text-muted">
          Project Name
          <input
            disabled={busy || savedId !== null}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="mt-1.5 w-full rounded-2xl border border-line bg-soft px-4 py-3 text-sm text-ink placeholder-muted focus:border-violet focus:outline-none transition"
            placeholder="e.g. ShopEase E-Commerce or PredictX ML Valuation"
          />
        </label>

        <label className="mt-5 block text-xs font-semibold uppercase tracking-wider text-muted">
          Software Requirements & Functional Scope
          <textarea
            disabled={busy || requirementSaved}
            value={description}
            onChange={(e) => { setRoute(null); setDescription(e.target.value); }}
            rows={7}
            className="mt-1.5 w-full rounded-2xl border border-line bg-soft px-4 py-3 text-sm text-ink placeholder-muted focus:border-violet focus:outline-none transition"
            placeholder="Describe features, user roles, data models, workflows, and AI/ML capabilities..."
          />
        </label>

        <div className="mt-5">
          <span className="caps text-xs text-muted block mb-2 font-semibold">
            Start from an example
          </span>
          <div className="flex flex-wrap items-center gap-2">
            {Object.entries(EXAMPLES).map(([k, v]) => (
              <button
                disabled={busy || savedId !== null} key={k}
                type="button"
                onClick={() => {
                  setRoute(null);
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

        <div className="mt-5 rounded-xl border border-line bg-soft p-4 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <strong>Automatic generation</strong>
            <button type="button" disabled={busy || description.trim().length < 10}
              className="rounded-lg border border-line-strong px-3 py-1.5 text-xs font-semibold hover:border-violet disabled:opacity-50"
              onClick={() => void checkRoute()}>Check this brief</button>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-muted">AgentForge chooses how to build from your requirements. Checking is optional and uses no model calls.
            For a local build, try the Local tracker example with two to six named text fields.</p>
          {route && <p role="status" className="mt-2 text-sm">
            {route.local ? "Local build available. " : route.local_only ? "Unsupported in local-only mode. " : ""}
            {route.summary}
          </p>}
        </div>

        {error && (
          <div role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
            {error}
          </div>
        )}

        <div className="mt-8 flex flex-wrap gap-4 items-center justify-between border-t border-line pt-6">
          <p className="text-xs text-muted">
            Next step · Requirement analysis
          </p>
          <button
            onClick={() => void submit()}
            disabled={busy || (!!route?.local_only && !route.local)}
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
