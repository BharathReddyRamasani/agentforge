"use client";

import { ArrowRight, Sparkles, Terminal, Play, CheckCircle2, Cpu, Database, Layers } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowLink, CountUp, Photo, Stat, Title, Badge } from "@/components/theme/Bits";
import { Button, ButtonLink } from "@/components/theme/Button";
import { Card, Grid } from "@/components/theme/Card";
import { Marquee, TestimonialSlider } from "@/components/theme/Content";
import { Footer } from "@/components/theme/Footer";
import { Holo } from "@/components/theme/Holo";
import { Nav } from "@/components/theme/Nav";
import { ProjectCard } from "@/components/theme/ProjectCard";
import { ServiceCard } from "@/components/theme/ServiceCard";
import {
  APPROACH_DATA,
  ECOSYSTEM_DATA,
  HOME_DATA,
  SERVICES_DATA,
  SHOWCASE_PROJECTS,
  TESTIMONIALS_DATA,
} from "@/components/theme/data";

const PROMPT_PRESETS = [
  {
    title: "🛍️ ShopEase — E-Commerce Platform",
    tag: "E-Commerce",
    prompt:
      "Build a modern e-commerce platform with product catalog, search, category filters, live shopping cart, checkout with COD/Card options, order confirmation, customer dashboard with status tracking, and admin product/order CRUD.",
  },
  {
    title: "📊 PredictX — Machine Learning Valuation",
    tag: "Machine Learning",
    prompt:
      "Build a Machine Learning valuation studio using XGBoost and Scikit-learn with live interactive feature sliders, loss curve convergence telemetry, preloaded training data, and real-time client inference calculator.",
  },
  {
    title: "🧠 DocuSense — Vector RAG Assistant",
    tag: "Generative AI",
    prompt:
      "Develop an enterprise Generative AI and Vector RAG assistant with Pinecone/pgvector retrieval, temperature controls, document chunking inspector, cosine similarity scores, and inline source citations.",
  },
  {
    title: "👁️ VisionInspect — Computer Vision Studio",
    tag: "Computer Vision",
    prompt:
      "Build a Computer Vision defect detection application with YOLOv8 object detection, interactive SVG bounding box overlays, confidence score slider, class filter tables, and real-time latency telemetry.",
  },
  {
    title: "⚡ FlowScale — Automation DAG Runner",
    tag: "Automation",
    prompt:
      "Design an enterprise workflow automation system with visual multi-node DAG runner, Celery background task streams, animated node execution states, and automated failure retries.",
  },
];

function Hero() {
  return (
    <Card as="section" className="px-5 pt-3 pb-8 sm:px-8 lg:pb-12 bg-white">
      <Nav />
      <div className="relative mt-4 flex flex-col lg:block lg:min-h-[640px] xl:min-h-[720px]">
        {/* Stats, top right */}
        <div className="order-1 mt-6 grid grid-cols-3 gap-3 sm:gap-6 sm:mt-8 lg:absolute lg:top-4 lg:right-0 lg:mt-0 lg:flex lg:gap-10">
          {HOME_DATA.stats.map((s) => (
            <Stat key={s.value} value={s.value} label={s.label} suffix={s.suffix} />
          ))}
        </div>

        {/* The 3D holographic turning knot */}
        <div className="order-3 mx-auto -my-2 w-[min(90vw,420px)] sm:w-[460px] lg:absolute lg:top-[4%] lg:left-[8%] lg:m-0 lg:w-[min(38vw,560px)]">
          <Holo kind="knot" motion priority />
        </div>

        {/* Captions, left */}
        <p className="caps relative z-10 order-2 mt-8 max-w-[13rem] text-muted lg:absolute lg:top-[38%] lg:left-0 lg:mt-0">
          {HOME_DATA.captionTop}
        </p>
        <p className="caps relative z-10 order-5 mt-6 max-w-[16rem] self-end text-right text-muted lg:absolute lg:top-[78%] lg:left-[10%] lg:mt-0 lg:self-auto">
          {HOME_DATA.captionBottom}
        </p>

        {/* Headline + Reach out, bottom right */}
        <div className="relative z-10 order-4 mt-6 flex flex-col items-end lg:absolute lg:right-0 lg:bottom-2 lg:mt-0">
          <div className="mb-4 sm:mb-6">
            <ArrowLink href="/projects/new">{HOME_DATA.reachOut}</ArrowLink>
          </div>
          <h1
            id="hero-title"
            className="display text-right text-[clamp(2.8rem,11.5vw,7.4rem)] text-ink"
          >
            {HOME_DATA.headline.map((line) => (
              <span key={line} className="block overflow-hidden pb-[0.03em]">
                <span className="block">{line}</span>
              </span>
            ))}
          </h1>
        </div>
      </div>
    </Card>
  );
}

function Services() {
  const [active, setActive] = useState(0);
  const shown = SERVICES_DATA.slice(0, 4);

  return (
    <section id="agents" aria-labelledby="services-title" className="grid gap-2.5 md:grid-cols-2">
      <Card className="flex min-h-[360px] flex-col justify-between p-6 sm:p-8 md:min-h-0 bg-white">
        <Title id="services-title" lines={HOME_DATA.servicesTitle} className="relative z-10 self-end" />
        <div
          aria-hidden
          className="pointer-events-none absolute bottom-[-18%] left-[-8%] w-[min(82%,460px)]"
        >
          <Holo kind="sphere" motion />
        </div>
        <div className="relative z-10 mt-auto flex items-end justify-between pt-8">
          <p className="max-w-xs text-sm text-muted">
            14 autonomous agents collaborate across architectural modeling, code generation, UI
            synthesis, and deterministic verification.
          </p>
          <ArrowLink href="/projects/new" tone="ink" size="sm">
            Launch Agent Swarm
          </ArrowLink>
        </div>
      </Card>

      <ul className="grid gap-2.5">
        {shown.map((s, i) => (
          <li key={s.slug}>
            <ServiceCard service={s} active={active === i} onActivate={() => setActive(i)} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function Manifesto() {
  return (
    <Card
      as="section"
      tone="night"
      aria-labelledby="manifesto-title"
      className="grid gap-8 p-6 sm:p-10 lg:grid-cols-[1.2fr_1fr] lg:gap-12"
    >
      <div className="flex flex-col justify-between gap-10">
        <Title id="manifesto-title" lines={HOME_DATA.manifestoTitle} align="left" size="lg" />
        <div className="grid max-w-lg grid-cols-3 gap-4 border-t border-white/10 pt-6">
          <Stat value={14} label={["Autonomous", "Agents"]} align="left" tone="light" />
          <Stat value={24} label={["Project", "Domains"]} align="left" tone="light" />
          <Stat value={100} label={["Isolated", "Sandboxes"]} suffix="%" align="left" tone="light" />
        </div>
      </div>
      <div className="flex flex-col gap-6">
        <p className="caps ml-auto max-w-[28rem] text-right text-[13px] leading-relaxed text-white">
          {HOME_DATA.manifesto}
        </p>
        <Photo src="/images/nocturne.webp" ratio="16/10" className="rounded-[22px] border border-white/10" />
      </div>
    </Card>
  );
}

function Approach() {
  return (
    <section id="architecture" aria-labelledby="approach-title" className="grid gap-2.5">
      <Card className="grid gap-6 p-6 sm:p-8 md:grid-cols-[1fr_auto] md:items-end bg-white">
        <p className="order-2 max-w-md text-muted md:order-1 text-base">
          A four-stage deterministic engineering pipeline ensuring zero halluncinations, verified
          prototypes, and full test coverage.
        </p>
        <Title id="approach-title" lines={HOME_DATA.approachTitle} className="order-1 md:order-2" />
      </Card>
      <ul className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
        {APPROACH_DATA.map((a) => (
          <li key={a.title} className="h-full">
            <Card
              tone={a.tone}
              className={`flex h-full min-h-[380px] flex-col p-6 sm:p-7 ${
                a.tone === "white" ? "border border-line" : ""
              }`}
            >
              <p
                className={`caps font-bold tracking-wider ${
                  a.tone === "white" ? "text-violet" : "text-white/80"
                }`}
              >
                {a.number}
              </p>
              <h3 className="mt-3 self-end text-right text-[clamp(1.25rem,1rem+0.7vw,1.6rem)] leading-[1.08] tracking-[-0.03em] font-semibold uppercase">
                {a.title.split(" ").map((w) => (
                  <span key={w} className="block">
                    {w}
                  </span>
                ))}
              </h3>
              <div className="mx-auto my-4 w-[60%] max-w-[200px]" aria-hidden>
                <Holo kind={a.art} motion />
              </div>
              <p
                className={`mt-auto text-sm leading-relaxed ${
                  a.tone === "white" ? "text-muted" : "text-white/90"
                }`}
              >
                {a.body}
              </p>
            </Card>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Work() {
  return (
    <section id="showcase" aria-labelledby="work-title" className="grid gap-2.5">
      <Card className="flex flex-wrap items-end justify-between gap-6 p-6 sm:p-8 bg-white">
        <div>
          <Title id="work-title" lines={HOME_DATA.workTitle} align="left" />
          <p className="mt-2 text-sm text-muted">
            End-to-end full-stack systems generated deterministically through AgentForge.
          </p>
        </div>
        <ArrowLink href="/templates">Explore All Templates</ArrowLink>
      </Card>
      <div className="grid gap-2.5 md:grid-cols-2">
        {SHOWCASE_PROJECTS.map((p) => (
          <ProjectCard key={p.slug} project={p} size="lg" className="h-full" />
        ))}
      </div>
    </section>
  );
}

function Testimony() {
  return (
    <section id="testimony" aria-labelledby="testimony-title" className="grid gap-2.5 lg:grid-cols-[1fr_1.45fr]">
      <Card className="flex min-h-[320px] flex-col justify-between gap-8 p-6 sm:p-8 bg-white">
        <Title id="testimony-title" lines={HOME_DATA.testimonyTitle} align="left" />
        <div className="flex items-end justify-between gap-6">
          <div className="w-28" aria-hidden>
            <Holo kind="star" motion />
          </div>
          <p className="max-w-[16rem] text-right text-muted text-sm">
            <span className="block text-4xl font-bold tracking-tight text-ink">4.9 / 5</span>
            Average prototype satisfaction rating across 350+ generated systems.
          </p>
        </div>
      </Card>
      <Card tone="violet" className="p-6 sm:p-10">
        <TestimonialSlider items={TESTIMONIALS_DATA} />
      </Card>
    </section>
  );
}

function Ecosystem() {
  return (
    <Card as="section" aria-label={HOME_DATA.clientsLabel} className="px-6 py-8 sm:px-8 bg-white">
      <p className="caps mb-5 text-muted text-center tracking-widest">{HOME_DATA.clientsLabel}</p>
      <Marquee items={ECOSYSTEM_DATA} />
    </Card>
  );
}

function PromptSandbox() {
  const router = useRouter();
  const [promptText, setPromptText] = useState(
    "Build a modern e-commerce platform with product browsing, shopping cart, order placement, and admin product CRUD."
  );

  const handleLaunch = () => {
    sessionStorage.setItem("agentforge_initial_prompt", promptText);
    router.push("/projects/new");
  };

  return (
    <Card id="features" as="section" className="p-6 sm:p-10 lg:p-12 bg-white">
      <div className="max-w-4xl mx-auto">
        <div className="text-center mb-8">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-violet-soft text-violet-deep text-xs font-semibold uppercase tracking-wider mb-3">
            <Sparkles className="h-3.5 w-3.5" />
            Interactive Prompt Engine
          </div>
          <h2 className="display text-3xl sm:text-5xl text-ink uppercase">
            Test Arbitrary Software Requirements
          </h2>
          <p className="mt-3 text-muted text-sm sm:text-base max-w-xl mx-auto">
            Select a reference architectural preset or enter any traditional, ML, RAG, or Computer
            Vision specification to experience AgentForge.
          </p>
        </div>

        {/* Presets */}
        <div className="flex flex-wrap items-center justify-center gap-2 mb-6">
          {PROMPT_PRESETS.map((p) => (
            <button
              key={p.tag}
              type="button"
              onClick={() => setPromptText(p.prompt)}
              className="px-4 py-2 rounded-full border border-line-strong bg-soft hover:bg-violet-soft hover:border-violet-light/50 text-xs font-semibold text-ink transition-all"
            >
              {p.title}
            </button>
          ))}
        </div>

        {/* Prompt Input Box */}
        <div className="relative rounded-[22px] border border-line bg-soft p-4 shadow-inner">
          <div className="flex items-center justify-between mb-2 px-1">
            <div className="flex items-center gap-2 text-xs font-mono text-muted">
              <Terminal className="h-3.5 w-3.5 text-violet" />
              <span>spec_intake.prompt</span>
            </div>
            <span className="caps text-[11px] text-muted">Zero Templates Required</span>
          </div>
          <textarea
            rows={4}
            value={promptText}
            onChange={(e) => setPromptText(e.target.value)}
            className="w-full resize-none bg-transparent font-sans text-sm sm:text-base text-ink placeholder-muted focus:outline-none"
            placeholder="Describe the application you want to build in full detail..."
          />
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line-strong/60 pt-3 mt-2">
            <div className="flex items-center gap-2 text-xs text-muted">
              <span className="flex h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
              <span>Universal Classifier Active (24 Categories)</span>
            </div>
            <Button
              variant="violet"
              size="md"
              onClick={handleLaunch}
              iconRight={<ArrowRight className="h-4 w-4" />}
            >
              Analyze & Build Prototype
            </Button>
          </div>
        </div>
      </div>
    </Card>
  );
}

function Cta() {
  return (
    <Card
      as="section"
      aria-labelledby="cta-title"
      className="grid gap-8 p-6 sm:p-10 md:grid-cols-[auto_1fr] md:items-end bg-white"
    >
      <div className="mx-auto w-[min(70vw,320px)] md:mx-0" aria-hidden>
        <Holo kind="cloud" motion />
      </div>
      <div className="flex flex-col items-end gap-6 text-right">
        <Title id="cta-title" lines={HOME_DATA.cta.title} size="lg" />
        <p className="max-w-lg text-muted text-base">{HOME_DATA.cta.body}</p>
        <ButtonLink
          href="/projects/new"
          variant="violet"
          size="lg"
          iconRight={<ArrowRight className="size-5" />}
        >
          {HOME_DATA.cta.action}
        </ButtonLink>
      </div>
    </Card>
  );
}

export default function HomePage() {
  return (
    <main className="min-h-screen bg-canvas p-2 sm:p-3">
      <div className="mx-auto max-w-[1600px] grid gap-2.5">
        <Hero />
        <Services />
        <Manifesto />
        <Approach />
        <Work />
        <Testimony />
        <Ecosystem />
        <PromptSandbox />
        <Cta />
        <Footer />
      </div>
    </main>
  );
}
