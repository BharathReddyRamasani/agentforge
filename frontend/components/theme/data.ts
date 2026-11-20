import type { HoloKind } from "./Holo";
import type { ServiceItem } from "./ServiceCard";
import type { ProjectItem } from "./ProjectCard";
import type { Quote } from "./Content";

export const SITE = {
  name: "AgentForge",
  tagline: "Autonomous AI Software Foundry & Swarm Engineering",
  email: "foundry@agentforge.dev",
  headline: ["AUTONOMOUS", "SOFTWARE", "FOUNDRY"],
};

export const HOME_DATA = {
  stats: [
    { value: 14, label: ["Specialized", "AI Agents"] },
    { value: 99, label: ["Verification", "Pass Rate"], suffix: "%" },
    { value: 180, label: ["Prototype Delivery", "Seconds"], suffix: "s" },
  ],
  captionTop: "Universal AI Software Foundry & Multi-Agent Swarm Engineering",
  captionBottom: "From natural language requirements to interactive prototypes and tested production code",
  headline: ["AUTONOMOUS", "SOFTWARE", "FOUNDRY"],
  reachOut: "Launch Studio",
  servicesTitle: ["SPECIALIZED", "SWARM CAPABILITIES"],
  manifestoTitle: ["A FOUNDRY", "FOR INFINITE", "SYSTEMS"],
  manifesto:
    "We believe software development should never be constrained to predefined templates or simple CRUD mockups. AgentForge is a universal autonomous software foundry: reading arbitrary domain requirements, classifying technical capability profiles, building live interactive prototypes for concept validation, and delivering tested, containerized codebases.",
  approachTitle: ["THE AUTONOMOUS", "ENGINEERING PROTOCOL"],
  workTitle: ["SELECTED", "GENERATED SYSTEMS"],
  testimonyTitle: ["TELEMETRY &", "FOUNDER TESTIMONIALS"],
  clientsLabel: "POWERED BY INDUSTRY-GRADE FOUNDATION MODELS & FRAMEWORKS",
  cta: {
    title: ["HAVE A SYSTEM", "IN MIND?"],
    body: "Enter your software requirements in plain English. AgentForge classifies technical capabilities, designs architecture, validates an interactive prototype, and engineers the full repository.",
    action: "Launch Autonomous Foundry",
  },
};

export const SERVICES_DATA: ServiceItem[] = [
  {
    slug: "machine-learning",
    title: "Machine Learning & AI Studios",
    short: "Feature engineering, loss convergence, and real-time client inference",
    art: "sphere",
    intro: "End-to-end ML lifecycle from EDA to live mathematical simulation and containerized FastAPI inference microservices.",
    deliverables: ["Interactive Feature Sliders", "Real-Time Inference", "Loss Curve Telemetry", "Scikit-learn & XGBoost"],
  },
  {
    slug: "genai-rag",
    title: "Generative AI & Vector RAG",
    short: "Vector retrieval, document chunking, and similarity inspector",
    art: "star",
    intro: "Semantic search and conversational RAG architectures with live cosine similarity scoring and citation tracing.",
    deliverables: ["Interactive Prompt Sandbox", "Vector Score Inspector", "Document Chunk Viewer", "LangChain & pgvector"],
  },
  {
    slug: "computer-vision",
    title: "Computer Vision & Edge AI",
    short: "Dynamic bounding box studios with confidence thresholds and class filters",
    art: "scissors",
    intro: "Visual AI pipelines supporting YOLOv8 object detection, segmentation masks, and latency telemetry.",
    deliverables: ["SVG Bounding Canvas", "Confidence Thresholding", "Class Filter Table", "OpenCV & YOLOv8"],
  },
  {
    slug: "automation-dag",
    title: "Workflow Automation & DAGs",
    short: "Multi-node DAG orchestrators with animated execution streams",
    art: "cloud",
    intro: "Resilient asynchronous workflow systems with Celery task queues, retry logic, and live execution streams.",
    deliverables: ["Visual DAG Runner", "Telemetry Stream", "Trigger-to-Action Flows", "Celery & Redis"],
  },
  {
    slug: "full-stack-web",
    title: "Full-Stack Web Platforms",
    short: "Responsive Next.js + FastAPI architectures with relational models",
    art: "prism",
    intro: "Modern SaaS platforms with role-based access control, responsive dashboards, and transactional databases.",
    deliverables: ["JWT Authentication", "Role-Based Access", "PostgreSQL / SQLite", "Tailwind Design System"],
  },
  {
    slug: "high-throughput-apis",
    title: "High-Throughput APIs & Services",
    short: "Interactive endpoint testers with payload simulators and OpenAPI specs",
    art: "knot",
    intro: "Production RESTful and gRPC backends with automated Pydantic schema validation and rate limiting.",
    deliverables: ["Interactive API Console", "OpenAPI / Swagger", "Pydantic Schemas", "Docker Packaging"],
  },
];

export const APPROACH_DATA = [
  {
    number: "01",
    title: "REQUIREMENTS ANALYSIS",
    art: "star" as HoloKind,
    tone: "white" as const,
    body: "Autonomous NLP agents extract business objectives, user roles, missing edge cases, and technical capabilities across 24 software classifications.",
  },
  {
    number: "02",
    title: "ARCHITECTURE & TECH STACK",
    art: "prism" as HoloKind,
    tone: "white" as const,
    body: "Requirement-driven technology selection: language, frontend, backend, database, ML framework, vector store, and deployment topology.",
  },
  {
    number: "03",
    title: "INTERACTIVE PROTOTYPE GATE",
    art: "knot" as HoloKind,
    tone: "violet" as const,
    body: "A working prototype with realistic data, interactive sliders, live inference, and SVG canvases. Engineering stays locked until human sign-off.",
  },
  {
    number: "04",
    title: "AUTONOMOUS SWARM BUILD",
    art: "sphere" as HoloKind,
    tone: "night" as const,
    body: "14 specialized AI agents engineer backend models, frontend interfaces, unit tests, and Docker deployment configs in isolated sandboxes.",
  },
];

export const SHOWCASE_PROJECTS: ProjectItem[] = [
  {
    slug: "shopease",
    client: "Retail & E-Commerce",
    year: "2026",
    title: "ShopEase Full-Stack E-Commerce",
    description: "Responsive storefront with live cart, checkout flow, JWT auth, and admin product/order management.",
    cover: "/images/halcyon.webp",
    disciplines: ["Next.js 15", "FastAPI", "PostgreSQL", "Tailwind CSS"],
    stack: "Full-Stack Web",
  },
  {
    slug: "predictx-ml",
    client: "FinTech & Real Estate",
    year: "2026",
    title: "PredictX Machine Learning Valuation",
    description: "Real-time client inference simulator with live feature sliders, loss curve convergence, and XGBoost models.",
    cover: "/images/meridian.webp",
    disciplines: ["Python", "XGBoost", "FastAPI", "DuckDB"],
    stack: "Machine Learning",
  },
  {
    slug: "docusense-rag",
    client: "Legal & Enterprise Intelligence",
    year: "2026",
    title: "DocuSense Vector RAG Assistant",
    description: "Knowledge-base semantic vector search with cosine similarity inspector, citation tracing, and prompt tuning.",
    cover: "/images/nocturne.webp",
    disciplines: ["LangChain", "pgvector", "FastAPI", "React"],
    stack: "Generative AI",
  },
  {
    slug: "vision-inspect",
    client: "Industrial Quality Control",
    year: "2026",
    title: "VisionInspect Real-Time Defect Detection",
    description: "Computer vision bounding box canvas with dynamic confidence sliders, latency metrics, and class filters.",
    cover: "/images/fold.webp",
    disciplines: ["YOLOv8", "OpenCV", "FastAPI", "WebSockets"],
    stack: "Computer Vision",
  },
];

export const TESTIMONIALS_DATA: Quote[] = [
  {
    quote:
      "AgentForge eliminated the 3-week prototype phase. The interactive prototype demonstrated the real user workflow immediately, and the generated codebase was production-grade clean.",
    name: "Dr. Elena Rostova",
    role: "Head of AI Engineering, Lumina Technologies",
  },
  {
    quote:
      "The mandatory prototype gate gave our stakeholders 100% confidence before a single backend test was written. The universal classification picked PyTorch and pgvector automatically.",
    name: "Marcus Vance",
    role: "Founder & CTO, HyperScale Systems",
  },
  {
    quote:
      "Having 14 specialized agents handle everything from Pydantic schemas to Docker compose files and Next.js interfaces is like having an elite startup team on call 24/7.",
    name: "Samantha Wei",
    role: "VP of Product, Quantix Software",
  },
];

export const ECOSYSTEM_DATA = [
  "OPENAI GPT-4O",
  "ANTHROPIC CLAUDE 3.5",
  "GOOGLE GEMINI 2.0",
  "PYTORCH",
  "HUGGING FACE",
  "FASTAPI",
  "NEXT.JS 15",
  "POSTGRESQL",
  "PGVECTOR",
  "CELERY",
  "DOCKER",
  "TAILWIND CSS",
];
