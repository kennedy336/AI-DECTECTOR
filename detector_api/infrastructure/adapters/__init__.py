"""Adaptateurs : traduisent les contrats métier en appels d'outils MCP précis."""
from detector_api.infrastructure.adapters.ai_detect import AIDetectAdapter
from detector_api.infrastructure.adapters.plagiarism_free import PlagiarismFreeAdapter

__all__ = ["AIDetectAdapter", "PlagiarismFreeAdapter"]
