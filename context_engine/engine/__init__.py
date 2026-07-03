"""
VIGYAAN Context Reasoning Engine package.

Exposes the main entry point `compute_context_risk()` so other modules
(e.g. api/server.py, run_demo.py) can simply do:

    from engine import compute_context_risk
    result = compute_context_risk(tick)
"""

from .fusion import compute_context_risk

__all__ = ["compute_context_risk"]
