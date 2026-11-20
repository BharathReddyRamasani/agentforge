"""Tests for AgentForge Universal Classification Engine & Universal Prototype Architecture."""

import pytest
from app.services.codegen.classifier import ProjectCategory, classify_project
from app.services.codegen.tech_selector import select_technologies
from app.services.codegen.prototype_renderer import render_prototype
from app.schemas.prototype import PrototypeSpec, Screen, ScreenSection, Theme


def test_classify_ml_project():
    req = "Build an end-to-end customer churn prediction system using XGBoost with hyperparameter tuning, ROC-AUC evaluation, and live feature inference."
    res = classify_project(req, "ChurnGuard")
    assert res.primary_category == ProjectCategory.MACHINE_LEARNING
    assert res.technical_profile.needs_ai_ml is True
    assert res.technical_profile.needs_model_training is True
    assert res.suggested_prototype_type == "ml_studio"

    tech = select_technologies(res)
    assert "Python" in tech.language
    assert "XGBoost" in tech.ml_framework or "Scikit-learn" in tech.ml_framework


def test_classify_genai_rag_project():
    req = "Develop an enterprise generative AI knowledge assistant using LangChain, RAG architecture, vector embeddings in pgvector, and a chat interface."
    res = classify_project(req, "DocuSense AI")
    assert res.primary_category == ProjectCategory.GENERATIVE_AI_LLM
    assert res.technical_profile.needs_vector_search is True
    assert res.suggested_prototype_type == "genai_rag"

    tech = select_technologies(res)
    assert "LangChain" in tech.backend or "FastAPI" in tech.backend
    assert "pgvector" in tech.vector_store


def test_classify_computer_vision_project():
    req = "Create a factory quality inspection system using OpenCV and YOLOv8 for real-time defect detection with camera stream bounding boxes."
    res = classify_project(req, "VisionInspect")
    assert res.primary_category == ProjectCategory.COMPUTER_VISION
    assert res.technical_profile.needs_computer_vision is True
    assert res.technical_profile.requires_specialized_hardware is True
    assert res.suggested_prototype_type == "computer_vision"

    tech = select_technologies(res)
    assert "YOLO" in tech.ml_framework or "OpenCV" in tech.ml_framework


def test_classify_automation_dag_project():
    req = "Build a robotic process automation workflow with scheduled DAG pipelines, webhooks, data transformation, and failure retries."
    res = classify_project(req, "AutoFlow")
    assert res.primary_category in (ProjectCategory.INTELLIGENT_AUTOMATION, ProjectCategory.RPA)
    assert res.technical_profile.needs_workflow_dag is True
    assert res.suggested_prototype_type == "automation_dag"

    tech = select_technologies(res)
    assert "Celery" in tech.backend or "FastAPI" in tech.backend


def test_classify_hybrid_project():
    req = "Build a telemedicine mobile application with live doctor video consultations and an embedded deep learning diagnosis assistant."
    res = classify_project(req, "TeleHealth AI")
    assert res.is_hybrid is True
    assert res.technical_profile.needs_ai_ml is True


def test_render_universal_prototype_ml():
    spec = PrototypeSpec(
        app_name="Predictive House Pricing",
        tagline="Real-time ML property valuation",
        theme=Theme(primary_color="#6366f1", accent_color="#0ea5e9", background_color="#0f172a"),
        screens=[
            Screen(
                name="Home",
                title="Property Valuation",
                sections=[
                    ScreenSection(type="hero", title="Instant Property Valuation"),
                    ScreenSection(type="stats", title="Market Stats", stats=[]),
                ]
            ),
            Screen(
                name="ML Studio",
                title="Model & Live Inference Studio",
                sections=[
                    ScreenSection(type="ml_studio", title="Interactive Model & Inference Workbench")
                ]
            ),
        ],
        navigation=["Home", "ML Studio"],
        user_flow=["View property overview", "Open ML Studio to adjust features and calculate price"],
        features=["Automated Valuation", "Feature Slider Inference", "Loss Curve Telemetry"],
        sample_data={"Valuations": ["San Francisco Villa — $1,250,000", "Seattle Loft — $680,000"]},
        roles=["Buyer", "Appraiser", "Administrator"]
    )

    html_out = render_prototype(spec)
    assert "<!DOCTYPE html>" in html_out
    assert "ML Studio" in html_out
    assert "runMLPrediction" in html_out
    assert "startMLTrainingSimulation" in html_out
    assert "Confidence: 94.6%" in html_out


def test_render_universal_prototype_genai():
    spec = PrototypeSpec(
        app_name="DocuSense RAG",
        tagline="Enterprise Knowledge Retrieval",
        theme=Theme(primary_color="#a855f7", accent_color="#38bdf8", background_color="#0f172a"),
        screens=[
            Screen(
                name="Home",
                title="Knowledge Hub",
                sections=[
                    ScreenSection(type="hero", title="Enterprise Document Intelligence"),
                ]
            ),
            Screen(
                name="RAG Studio",
                title="Interactive Retrieval Studio",
                sections=[
                    ScreenSection(type="genai_rag", title="Generative AI & Semantic Retrieval Studio")
                ]
            ),
        ],
        navigation=["Home", "RAG Studio"],
        user_flow=["Explore knowledge hub", "Ask questions and inspect semantic citations"],
        features=["Semantic Document Retrieval", "Prompt Tuning", "Citation Inspector"],
        sample_data={"Documents": ["Engineering Handbook v2 — 180 pages", "Security Policy — 45 pages"]},
        roles=["Employee", "Knowledge Manager"]
    )

    html_out = render_prototype(spec)
    assert "<!DOCTYPE html>" in html_out
    assert "RAG Studio" in html_out
    assert "sendGenAIMessage" in html_out
    assert "Cosine Similarity" in html_out
