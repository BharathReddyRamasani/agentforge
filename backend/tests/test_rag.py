"""RAG pipeline: chunking, indexing, relevance-ranked retrieval with metadata filters."""

import tempfile

from app.rag.pipeline import RAGPipeline, chunk_text
from app.rag.vectorstore import VectorStore


def test_chunk_text_splits_long_content():
    long_text = "Requirement analysis. " * 200
    chunks = chunk_text(long_text)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)
    assert chunk_text("") == []
    assert len(chunk_text("short")) == 1


def test_reindex_replaces_same_version_and_preserves_explicit_history(tmp_path):
    pipeline = RAGPipeline(VectorStore(str(tmp_path)))
    pipeline.index_artifact(1, "plan", 1, 1, "plan", "planner", "Old booking flow")
    pipeline.index_artifact(1, "plan", 1, 1, "plan", "planner", "Corrected booking flow")
    pipeline.index_artifact(1, "plan", 2, 2, "plan", "planner", "Approved booking flow")
    assert pipeline.store.count(1) == 2
    assert all(block.version == 2 for block in pipeline.retrieve(1, "booking"))
    assert pipeline.retrieve(1, "booking", version=1)[0].text == "Corrected booking flow"
    assert pipeline.retrieve(2, "booking") == []


def test_corrupt_namespace_is_reported_and_preserved(tmp_path):
    path = tmp_path / "project_1.json"
    path.write_text("{broken")
    import pytest
    with pytest.raises(ValueError):
        VectorStore(str(tmp_path)).add(1, "plan", 1, 1, "plan", "planner", "new")
    assert path.read_text() == "{broken"


def test_vector_store_retrieval_ranking():
    store = VectorStore(base_dir=tempfile.mkdtemp())
    store.add(1, "plan", 0, 1, "plan", "planning", "The prototype has login, dashboard and appointment booking screens")
    store.add(1, "test_results", 0, 1, "testing", "tests", "Pytest suite executed against the backend API")
    results = store.search(1, "prototype screens login dashboard")
    assert len(results) == 2
    assert results[0].artifact_type == "plan"
    assert results[0].score >= results[1].score
    assert results[0].source == "planning"
    assert results[0].version == 1


def test_vector_store_metadata_filtering():
    store = VectorStore(base_dir=tempfile.mkdtemp())
    store.add(1, "plan", 0, 1, "plan", "planning", "appointment booking flow")
    store.add(1, "feedback", 0, 1, "prototype", "user", "please change the color scheme")
    results = store.search(1, "appointment", artifact_types=["plan"])
    assert len(results) == 1
    assert results[0].artifact_type == "plan"


def test_rag_pipeline_end_to_end():
    pipeline = RAGPipeline(VectorStore(base_dir=tempfile.mkdtemp()))
    count = pipeline.index_artifact(7, "requirement", 1, 1, "analyze", "user", "Hospital system with patient registration and doctor appointments")
    assert count >= 1
    blocks = pipeline.retrieve(7, "patient registration")
    assert len(blocks) >= 1
    rendered = pipeline.build_context_section(blocks)
    assert "requirement" in rendered
    assert pipeline.build_context_section([]).startswith("(no retrieved")
