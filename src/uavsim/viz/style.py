"""Matplotlib style for uavsim figures (PRD 9.12, 21.4 item 15).

This is the only Python module allowed to hold styling values. The real style is
generated from Impeccable's ``frontend/src/design/tokens.json`` in Phase 8. Until that
file exists, the functions here return Matplotlib defaults plus one engineering
placeholder (figure size, so the 10 km debug map is legible). No visual decisions are
made here; see ADR 0005.
"""

from pathlib import Path
from typing import Any

from matplotlib.typing import RcKeyType

TOKENS_PATH = Path(__file__).resolve().parents[3] / "frontend" / "src" / "design" / "tokens.json"

# Engineering placeholder, replaced by tokens in Phase 8.
_PLACEHOLDER_FIGSIZE_IN = (10.0, 10.0)


def rc_params() -> dict[RcKeyType, Any]:
    """Matplotlib rcParams for uavsim figures (empty = Matplotlib defaults)."""
    return {}


def figure_kwargs() -> dict[str, Any]:
    """Keyword arguments for ``Figure``."""
    return {"figsize": _PLACEHOLDER_FIGSIZE_IN}
