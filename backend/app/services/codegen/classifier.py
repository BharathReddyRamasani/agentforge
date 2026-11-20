"""Universal Project Classification Engine for AgentForge.

Analyzes natural-language software requirements to determine:
1. Primary and secondary project categories (24+ engineering categories supported).
2. Hybrid category composition (e.g. Healthcare + ML, E-Commerce + Recommendation).
3. Technical capability requirements (AI/ML, Data Processing, Frontend, Backend, Database,
   Streaming, Specialized Hardware, External APIs, Model Training).
4. Missing information detection & clarification questions.
"""

import re
from dataclasses import dataclass, field
from enum import Enum


class ProjectCategory(str, Enum):
    WEB_APPLICATION = "Web Application Development"
    MOBILE_APPLICATION = "Mobile Application Development"
    DESKTOP_APPLICATION = "Desktop Application Development"
    BACKEND_API = "Backend/API Development"
    AI_APPLICATION = "AI Application Development"
    MACHINE_LEARNING = "Machine Learning Development"
    DEEP_LEARNING = "Deep Learning Development"
    NLP = "Natural Language Processing"
    COMPUTER_VISION = "Computer Vision"
    DATA_SCIENCE = "Data Science"
    DATA_ANALYTICS_BI = "Data Analytics and Business Intelligence"
    DATA_ENGINEERING = "Data Engineering"
    GENERATIVE_AI_LLM = "Generative AI and LLM Applications"
    INTELLIGENT_AUTOMATION = "Intelligent Automation"
    RPA = "Robotic Process Automation"
    CLOUD_DEVOPS = "Cloud and DevOps Engineering"
    IOT_EMBEDDED = "IoT and Embedded Systems"
    BLOCKCHAIN = "Blockchain Development"
    GAME_DEVELOPMENT = "Game Development"
    SCIENTIFIC_COMPUTING = "Scientific Computing"
    SIMULATION_OPTIMIZATION = "Simulation and Optimization"
    CYBERSECURITY = "Cybersecurity Software"
    DISTRIBUTED_SYSTEMS = "Distributed Systems"
    CUSTOM_SOFTWARE = "Custom Software Development"


@dataclass
class TechnicalProfile:
    needs_frontend: bool = True
    needs_backend: bool = True
    needs_database: bool = True
    needs_ai_ml: bool = False
    needs_model_training: bool = False
    needs_data_pipeline: bool = False
    needs_vector_search: bool = False
    needs_computer_vision: bool = False
    needs_realtime_streaming: bool = False
    needs_mobile_shell: bool = False
    needs_api_console: bool = False
    needs_workflow_dag: bool = False
    requires_specialized_hardware: bool = False
    hardware_notes: str = ""


@dataclass
class ClassificationResult:
    primary_category: ProjectCategory
    secondary_categories: list[ProjectCategory] = field(default_factory=list)
    is_hybrid: bool = False
    hybrid_label: str = ""
    domain_label: str = ""
    technical_profile: TechnicalProfile = field(default_factory=TechnicalProfile)
    identified_capabilities: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    clarification_questions: list[str] = field(default_factory=list)
    suggested_prototype_type: str = "web"  # web | ml_studio | data_science | genai_rag | computer_vision | automation_dag | api_console | mobile


# Keyword signatures for universal classification
CATEGORY_PATTERNS = {
    ProjectCategory.GENERATIVE_AI_LLM: [
        r"\b(?:llm|generative ai|gpt|rag|retrieval-augmented|langchain|llamaindex|vector database|embedding|embeddings|prompt engineering|chatbot|chat interface|knowledge base|q&a bot)\b",
    ],
    ProjectCategory.COMPUTER_VISION: [
        r"\b(?:computer vision|yolo|object detection|image segmentation|opencv|bounding box|image classification|facial recognition|optical character recognition|ocr|video analytics|defect detection|camera stream)\b",
    ],
    ProjectCategory.DEEP_LEARNING: [
        r"\b(?:deep learning|neural network|pytorch|tensorflow|cnn|rnn|lstm|transformer|keras|jax|gpu training|cuda|backprop|autoencoder)\b",
    ],
    ProjectCategory.MACHINE_LEARNING: [
        r"\b(?:machine learning|scikit-learn|xgboost|lightgbm|catboost|regression|classification model|churn prediction|random forest|decision tree|predictive model|hyperparameter|feature engineering|cross-validation|model evaluation|roc-auc|confusion matrix)\b",
    ],
    ProjectCategory.DATA_SCIENCE: [
        r"\b(?:data science|exploratory data analysis|eda|statistical analysis|pandas|numpy|distribution|correlation matrix|hypothesis testing|scipy|insights|anomaly detection|data visualization|data cleaning)\b",
    ],
    ProjectCategory.DATA_ANALYTICS_BI: [
        r"\b(?:business intelligence|bi dashboard|kpi metrics|sales analytics|power bi|tableau|data analytics|revenue trends|executive summary|cohort analysis|retention rate|churn rate)\b",
    ],
    ProjectCategory.DATA_ENGINEERING: [
        r"\b(?:data engineering|etl|elt|apache spark|airflow|kafka|dbt|data warehouse|data lake|bigquery|snowflake|pipeline orchestration|stream processing|batch processing)\b",
    ],
    ProjectCategory.INTELLIGENT_AUTOMATION: [
        r"\b(?:automation|workflow automation|rpa|robotic process automation|scheduled task|cron|webhook|zapier-like|pipeline runner|dag|trigger|playwright bot|scraping automation|orchestrator)\b",
    ],
    ProjectCategory.MOBILE_APPLICATION: [
        r"\b(?:mobile app|ios|android|react native|flutter|swift|kotlin|mobile first|smartphone|push notification|tablet app|bottom navigation|touch gestures)\b",
    ],
    ProjectCategory.BACKEND_API: [
        r"\b(?:rest api|graphql|fastapi|grpc|microservice|backend service|api gateway|swagger|endpoints|webhook receiver|crud api|jwt auth)\b",
    ],
    ProjectCategory.IOT_EMBEDDED: [
        r"\b(?:iot|internet of things|embedded|sensor|raspberry pi|arduino|mqtt|telemetry|edge computing|device management|firmware)\b",
    ],
    ProjectCategory.CYBERSECURITY: [
        r"\b(?:cybersecurity|vulnerability scanner|penetration testing|siem|intrusion detection|auth0|waf|threat intelligence|audit log|zero trust)\b",
    ],
    ProjectCategory.BLOCKCHAIN: [
        r"\b(?:blockchain|smart contract|ethereum|solidity|web3|crypto|ledger|token|nft|dapp)\b",
    ],
    ProjectCategory.GAME_DEVELOPMENT: [
        r"\b(?:game|unity|unreal|godot|physics engine|sprite|gameplay|multiplayer game)\b",
    ],
    ProjectCategory.SCIENTIFIC_COMPUTING: [
        r"\b(?:scientific computing|simulation|numerical simulation|monte carlo|finite element|physics simulation|mathematical model)\b",
    ],
}


def classify_project(requirement_text: str, project_name: str = "") -> ClassificationResult:
    """Classifies a user's natural language requirements into comprehensive categories."""
    text = f"{project_name} {requirement_text}".lower()

    scores: dict[ProjectCategory, int] = {}
    for cat, patterns in CATEGORY_PATTERNS.items():
        score = 0
        for pat in patterns:
            matches = re.findall(pat, text, re.IGNORECASE)
            score += len(matches)
        if score > 0:
            scores[cat] = score

    # Check for Web Application keywords
    web_score = len(re.findall(r"\b(?:web|website|portal|dashboard|frontend|react|next\.js|browser|html|css|ui)\b", text))
    if web_score > 0:
        scores[ProjectCategory.WEB_APPLICATION] = web_score

    # Determine primary category
    if scores:
        sorted_cats = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        primary = sorted_cats[0][0]
        secondaries = [c[0] for c in sorted_cats[1:] if c[1] >= 1]
    else:
        primary = ProjectCategory.WEB_APPLICATION
        secondaries = [ProjectCategory.CUSTOM_SOFTWARE]

    # Check for hybrid classification
    is_hybrid = False
    hybrid_label = ""
    ai_cats = {
        ProjectCategory.MACHINE_LEARNING,
        ProjectCategory.DEEP_LEARNING,
        ProjectCategory.GENERATIVE_AI_LLM,
        ProjectCategory.COMPUTER_VISION,
        ProjectCategory.NLP,
        ProjectCategory.DATA_SCIENCE,
    }

    if primary in ai_cats and any(c in (ProjectCategory.WEB_APPLICATION, ProjectCategory.MOBILE_APPLICATION) for c in secondaries):
        is_hybrid = True
        sec_name = "Web Platform" if ProjectCategory.WEB_APPLICATION in secondaries else "Mobile App"
        hybrid_label = f"{sec_name} + {primary.value}"
    elif primary in (ProjectCategory.WEB_APPLICATION, ProjectCategory.MOBILE_APPLICATION) and any(c in ai_cats for c in secondaries):
        is_hybrid = True
        ai_match = next(c for c in secondaries if c in ai_cats)
        hybrid_label = f"{primary.value} + {ai_match.value}"
    elif len(secondaries) >= 1:
        is_hybrid = True
        hybrid_label = f"{primary.value} + {secondaries[0].value}"

    # Build Technical Profile
    profile = TechnicalProfile()
    if primary in (ProjectCategory.MACHINE_LEARNING, ProjectCategory.DEEP_LEARNING, ProjectCategory.AI_APPLICATION):
        profile.needs_ai_ml = True
        profile.needs_model_training = bool(re.search(r"\b(?:train|retrain|fitting|hyperparameter|epoch|loss)\b", text))
        profile.needs_data_pipeline = True
    elif primary == ProjectCategory.GENERATIVE_AI_LLM or ProjectCategory.GENERATIVE_AI_LLM in secondaries:
        profile.needs_ai_ml = True
        profile.needs_vector_search = True
        profile.needs_database = True
    elif primary == ProjectCategory.COMPUTER_VISION or ProjectCategory.COMPUTER_VISION in secondaries:
        profile.needs_ai_ml = True
        profile.needs_computer_vision = True
        profile.requires_specialized_hardware = True
        profile.hardware_notes = "GPU acceleration recommended (CUDA / TensorRT) for high-FPS video inference."
    elif primary in (ProjectCategory.DATA_SCIENCE, ProjectCategory.DATA_ANALYTICS_BI):
        profile.needs_data_pipeline = True
        profile.needs_database = True
    elif primary == ProjectCategory.INTELLIGENT_AUTOMATION or primary == ProjectCategory.RPA:
        profile.needs_workflow_dag = True
        profile.needs_backend = True
    elif primary == ProjectCategory.BACKEND_API:
        profile.needs_frontend = False
        profile.needs_api_console = True
    elif primary == ProjectCategory.MOBILE_APPLICATION:
        profile.needs_mobile_shell = True

    # Check for explicit hardware or deployment needs
    if re.search(r"\b(?:gpu|cuda|tpu|camera|embedded|sensor|raspberry)\b", text):
        profile.requires_specialized_hardware = True
        if not profile.hardware_notes:
            profile.hardware_notes = "Requires specialized hardware / GPU acceleration."

    # Determine suggested prototype type
    if primary == ProjectCategory.GENERATIVE_AI_LLM or ProjectCategory.GENERATIVE_AI_LLM in secondaries:
        proto_type = "genai_rag"
    elif primary == ProjectCategory.COMPUTER_VISION or ProjectCategory.COMPUTER_VISION in secondaries:
        proto_type = "computer_vision"
    elif primary in (ProjectCategory.MACHINE_LEARNING, ProjectCategory.DEEP_LEARNING):
        proto_type = "ml_studio"
    elif primary in (ProjectCategory.DATA_SCIENCE, ProjectCategory.DATA_ANALYTICS_BI):
        proto_type = "data_science"
    elif primary in (ProjectCategory.INTELLIGENT_AUTOMATION, ProjectCategory.RPA, ProjectCategory.DATA_ENGINEERING):
        proto_type = "automation_dag"
    elif primary == ProjectCategory.BACKEND_API:
        proto_type = "api_console"
    elif primary == ProjectCategory.MOBILE_APPLICATION:
        proto_type = "mobile"
    else:
        proto_type = "web"

    # Identify Missing Information & Clarification Questions
    missing = []
    questions = []

    if profile.needs_ai_ml or profile.needs_data_pipeline:
        if not re.search(r"\b(?:dataset|csv|records|data source|database|historical)\b", text):
            missing.append("Specific dataset schema, format (CSV/JSON/SQL), and size are not specified.")
            questions.append("Do you have an existing dataset for model training, or should AgentForge synthesize a representative benchmark dataset?")
        if not re.search(r"\b(?:metric|accuracy|f1|precision|latency|target)\b", text):
            missing.append("Evaluation metric and target optimization variable (e.g. RMSE, F1-score) are not defined.")
            questions.append("What is your primary evaluation metric (e.g. classification accuracy vs false positive minimization)?")

    if profile.needs_computer_vision:
        if not re.search(r"\b(?:resolution|fps|camera|image format|video)\b", text):
            missing.append("Input resolution, camera framerate (FPS), and inference latency budgets are unstated.")
            questions.append("Will the computer vision system process live RTSP video streams or static image uploads?")

    if primary == ProjectCategory.GENERATIVE_AI_LLM:
        if not re.search(r"\b(?:openai|anthropic|claude|llama|huggingface|local)\b", text):
            missing.append("Preferred LLM foundation model or hosting tier (Cloud API vs Self-hosted OSS) not specified.")
            questions.append("Would you prefer an external LLM API (OpenAI/Anthropic) or a private self-hosted model (e.g. Llama 3 via vLLM)?")

    if not re.search(r"\b(?:role|admin|user|customer|permission)\b", text):
        missing.append("Explicit user roles and permission boundaries are not detailed.")
        questions.append("What distinct user roles will interact with this system (e.g., Researcher vs Administrator)?")

    # Extract identified capabilities
    capabilities = [primary.value]
    if secondaries:
        capabilities.extend([s.value for s in secondaries[:3]])
    if profile.needs_vector_search:
        capabilities.append("Vector Embeddings & Semantic Search")
    if profile.needs_model_training:
        capabilities.append("Automated Model Training & Evaluation")
    if profile.needs_workflow_dag:
        capabilities.append("DAG Workflow Engine")

    # Domain Label
    domain_label = hybrid_label if is_hybrid else primary.value

    return ClassificationResult(
        primary_category=primary,
        secondary_categories=secondaries,
        is_hybrid=is_hybrid,
        hybrid_label=hybrid_label,
        domain_label=domain_label,
        technical_profile=profile,
        identified_capabilities=capabilities,
        missing_information=missing,
        clarification_questions=questions,
        suggested_prototype_type=proto_type,
    )
