"""Intelligent Technology Selection Engine for AgentForge.

Requirement-driven technology selection across all engineering disciplines:
Web, Mobile, Desktop, Machine Learning, Deep Learning, NLP, Generative AI,
Computer Vision, Data Science, Data Engineering, IoT, Automation, etc.
"""

from dataclasses import dataclass, field
from app.services.codegen.classifier import ClassificationResult, ProjectCategory


@dataclass
class SelectedTechStack:
    language: str
    frontend: str
    backend: str
    database: str
    ml_framework: str = ""
    data_processing: str = ""
    vector_store: str = ""
    containerization: str = "Docker + docker-compose"
    cloud_deployment: str = "Docker Container / AWS ECS / Cloud Run"
    rationale: dict[str, str] = field(default_factory=dict)

    def summary(self) -> str:
        parts = [f"Language: {self.language}"]
        if self.frontend and self.frontend != "None (Headless API)":
            parts.append(f"Frontend: {self.frontend}")
        if self.backend:
            parts.append(f"Backend: {self.backend}")
        if self.database:
            parts.append(f"Database: {self.database}")
        if self.ml_framework:
            parts.append(f"ML/DL: {self.ml_framework}")
        if self.data_processing:
            parts.append(f"Data: {self.data_processing}")
        if self.vector_store:
            parts.append(f"Vector Store: {self.vector_store}")
        return " • ".join(parts)


def select_technologies(classification: ClassificationResult, user_preferences: str = "") -> SelectedTechStack:
    """Selects the optimal, requirement-driven technology combination."""
    pref = user_preferences.lower()
    primary = classification.primary_category
    profile = classification.technical_profile

    # Defaults
    lang = "Python 3.11+"
    frontend = "React 18 + TypeScript + Tailwind CSS"
    backend = "FastAPI (Async Python)"
    db = "PostgreSQL + SQLAlchemy 2.0"
    ml = ""
    data = ""
    vector = ""
    rationale = {}

    # Category-specific selections
    if primary == ProjectCategory.GENERATIVE_AI_LLM or profile.needs_vector_search:
        lang = "Python 3.11+ / TypeScript"
        frontend = "React 18 + Tailwind CSS + Lucide Icons"
        backend = "FastAPI + LangChain / LlamaIndex"
        db = "PostgreSQL (pgvector) / Qdrant"
        ml = "Hugging Face Transformers + OpenAI / Anthropic APIs"
        vector = "pgvector / ChromaDB / Qdrant"
        data = "Tiktoken + LangChain Document Loaders"
        rationale["vector"] = "pgvector provides seamless unified relational and embedding storage."
        rationale["backend"] = "FastAPI provides native async streaming support for token generation."

    elif primary == ProjectCategory.COMPUTER_VISION:
        lang = "Python 3.11+ (C++ bindings)"
        frontend = "React 18 + HTML5 Canvas + Tailwind CSS"
        backend = "FastAPI + OpenCV + Ultralytics YOLOv8"
        db = "PostgreSQL + S3/MinIO Object Storage for images"
        ml = "PyTorch + Ultralytics YOLOv8 + OpenCV"
        data = "NumPy + Albumentations image augmentations"
        rationale["ml"] = "YOLOv8 + PyTorch delivers state-of-the-art real-time detection speed."
        rationale["frontend"] = "HTML5 Canvas enables zero-latency bounding box and segmentation rendering."

    elif primary in (ProjectCategory.DEEP_LEARNING, ProjectCategory.MACHINE_LEARNING):
        lang = "Python 3.11+ (Scientific Stack)"
        frontend = "React 18 + Chart.js / Recharts + Tailwind CSS"
        backend = "FastAPI + MLflow Model Serving"
        db = "PostgreSQL + Parquet files"
        ml = "PyTorch / Scikit-learn + XGBoost + LightGBM"
        data = "Pandas + NumPy + SciPy"
        rationale["ml"] = "Scikit-learn + XGBoost provide high tabular accuracy, PyTorch supports complex nets."
        rationale["backend"] = "FastAPI enables low-latency microsecond model inference endpoints."

    elif primary in (ProjectCategory.DATA_SCIENCE, ProjectCategory.DATA_ANALYTICS_BI):
        lang = "Python 3.11+ (Data Stack)"
        frontend = "React 18 + Chart.js / Recharts Analytics + Tailwind CSS"
        backend = "FastAPI + DuckDB / DuckDB-Wasm"
        db = "PostgreSQL / ClickHouse (OLAP) + Parquet"
        data = "Pandas + NumPy + SciPy + DuckDB"
        rationale["data"] = "DuckDB allows instantaneous columnar analytics on tabular datasets."
        rationale["database"] = "ClickHouse / PostgreSQL allows fast aggregations and time-series rollups."

    elif primary in (ProjectCategory.DATA_ENGINEERING, ProjectCategory.INTELLIGENT_AUTOMATION, ProjectCategory.RPA):
        lang = "Python 3.11+"
        frontend = "React 18 (Workflow DAG Studio) + Tailwind CSS"
        backend = "FastAPI + Celery / Temporal / Prefect"
        db = "PostgreSQL + Redis (task broker & state store)"
        data = "Apache Spark / dbt / Pandas"
        rationale["backend"] = "Celery + Redis guarantees reliable asynchronous distributed task execution."
        rationale["db"] = "PostgreSQL provides transactional audit logging for all automated runs."

    elif primary == ProjectCategory.MOBILE_APPLICATION:
        lang = "TypeScript"
        frontend = "React Native / Expo + React 18 Mobile Shell"
        backend = "FastAPI (Async Python REST)"
        db = "PostgreSQL + Supabase / Redis cache"
        rationale["frontend"] = "React Native / Mobile Shell delivers fluid cross-platform iOS & Android experiences."

    elif primary == ProjectCategory.BACKEND_API:
        lang = "Python 3.11+ / Node.js"
        frontend = "None (Headless API) + Interactive Swagger Docs"
        backend = "FastAPI + Pydantic v2 + OAuth2"
        db = "PostgreSQL + Redis Cache"
        rationale["frontend"] = "Pure headless API with auto-generated OpenAPI v3 documentation."
        rationale["backend"] = "FastAPI ensures strict schema validation and high throughput."

    elif primary == ProjectCategory.IOT_EMBEDDED:
        lang = "Python 3.11+ / C++"
        frontend = "React 18 (Telemetry Dashboard) + Tailwind CSS"
        backend = "FastAPI + MQTT Client (paho-mqtt)"
        db = "TimescaleDB / InfluxDB (Time-series) + PostgreSQL"
        data = "NumPy + Pandas time-series aggregations"
        rationale["db"] = "TimescaleDB excels at high-frequency sensor ingest and time-bucket aggregations."

    # User preference overrides
    if "django" in pref:
        backend = "Django REST Framework"
    elif "node" in pref or "express" in pref:
        backend = "Node.js + Express.js + TypeScript"
    if "mongodb" in pref:
        db = "MongoDB + Mongoose"
    elif "sqlite" in pref:
        db = "SQLite + SQLAlchemy"
    if "vue" in pref:
        frontend = "Vue 3 + Vite + Tailwind CSS"
    elif "angular" in pref:
        frontend = "Angular 17 + TypeScript"
    elif "next" in pref or "nextjs" in pref:
        frontend = "Next.js 15 (App Router) + Tailwind CSS"

    return SelectedTechStack(
        language=lang,
        frontend=frontend,
        backend=backend,
        database=db,
        ml_framework=ml,
        data_processing=data,
        vector_store=vector,
        rationale=rationale,
    )
