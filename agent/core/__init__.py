"""ORIS — Agent Core Package
Provides clean public API:
  run_with_fallback(prompt, agent_type) → result
  route_intent(query) → intent string
"""
from .executor import run_with_fallback
from .planner import route_intent

__all__ = ["run_with_fallback", "route_intent"]
