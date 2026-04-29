"""ORIS — Agent Package
Backward-compatible re-export dari agent.core.
"""
from agent.core.executor import run_with_fallback
from agent.core.planner import route_intent, needs_writer

__all__ = ["run_with_fallback", "route_intent", "needs_writer"]
