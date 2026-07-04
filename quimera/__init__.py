"""
TheAnd — Quimera MarkX. ALL imports are lazy via __getattr__ (PEP 562).
"""
import logging
logger = logging.getLogger("quimera")

__all__ = [
    "DetectionEngine", "QuimeraOrchestrator", "OrchestratorConfig",
    "Planner", "KnowledgeBroker", "CandidateGenerator", "ASTPatcher",
    "CandidateRanker", "EvidenceScore", "QuimeraVault", "EngineeringAssistant",
    "QuimeraBrain", "AutonomousPipeline",
]

def __getattr__(name):
    _map = {
        "DetectionEngine": ("quimera.detection_engine", "DetectionEngine"),
        "QuimeraOrchestrator": ("quimera.orchestrator", "QuimeraOrchestrator"),
        "OrchestratorConfig": ("quimera.orchestrator", "OrchestratorConfig"),
        "Planner": ("quimera.planner", "Planner"),
        "KnowledgeBroker": ("quimera.knowledge_broker", "KnowledgeBroker"),
        "CandidateGenerator": ("quimera.candidate_generator", "CandidateGenerator"),
        "ASTPatcher": ("quimera.ast_patcher", "ASTPatcher"),
        "CandidateRanker": ("quimera.candidate_ranker", "CandidateRanker"),
        "EvidenceScore": ("quimera.evidence_score", "EvidenceScore"),
        "QuimeraVault": ("quimera.vault", "QuimeraVault"),
        "EngineeringAssistant": ("quimera.engineering_assistant", "EngineeringAssistant"),
        "QuimeraBrain": ("quimera.brain", "QuimeraBrain"),
        "AutonomousPipeline": ("quimera.pipeline", "AutonomousPipeline"),
    }
    if name in _map:
        import importlib
        mod_path, attr = _map[name]
        return getattr(importlib.import_module(mod_path), attr)
    raise AttributeError(f"module has no attribute '{name}'")
