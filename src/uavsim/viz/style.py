"""Matplotlib style for uavsim figures, generated from design tokens (PRD 9.12, 21.4 item 15).

This is the only Python module allowed to hold styling values, and it holds none of its
own: everything comes from Impeccable's ``frontend/src/design/tokens.json``. Until that
file exists, Matplotlib defaults apply (plus the debug map's figure-size placeholder).

The token paths read here are the contract with Phase 8B (ADR 0024). Each value may be
plain or a DTCG token object (``{"$value": ...}``). A missing path keeps the Matplotlib
default, so the converter works with a partial token file.
"""

import json
from pathlib import Path
from typing import Any

from matplotlib.typing import RcKeyType

TOKENS_PATH = Path(__file__).resolve().parents[3] / "frontend" / "src" / "design" / "tokens.json"

# Engineering placeholder for the 10 km debug map; replaced by ``size.chart.figure_in``.
_PLACEHOLDER_FIGSIZE_IN = (10.0, 10.0)

# token path -> rcParams keys it sets (ADR 0024).
_RC: dict[str, tuple[RcKeyType, ...]] = {
    "color.chart.background": ("figure.facecolor", "axes.facecolor", "savefig.facecolor"),
    "color.chart.text": ("text.color", "axes.labelcolor", "xtick.color", "ytick.color"),
    "color.chart.axis": ("axes.edgecolor",),
    "color.chart.grid": ("grid.color",),
    "font.family.chart": ("font.family",),
    "font.size.chart": ("font.size",),
    "size.chart.figure_in": ("figure.figsize",),
    "size.chart.line_width": ("lines.linewidth",),
    "size.chart.dpi": ("savefig.dpi",),
}
_CATEGORICAL = "color.chart.categorical"
_SEMANTIC = "color.semantic"


def load_tokens(path: Path = TOKENS_PATH) -> dict[str, Any]:
    """The token tree, or ``{}`` before Impeccable has written it."""
    if not path.is_file():
        return {}
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the token file must hold a JSON object")
    return data


def _get(tokens: dict[str, Any], dotted: str) -> Any:  # noqa: ANN401 - token values are JSON
    node: Any = tokens
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node["$value"] if isinstance(node, dict) and "$value" in node else node


def rc_params(tokens: dict[str, Any] | None = None) -> dict[RcKeyType, Any]:
    """Matplotlib rcParams from the tokens (empty = Matplotlib defaults)."""
    t = load_tokens() if tokens is None else tokens
    rc: dict[RcKeyType, Any] = {}
    for path, keys in _RC.items():
        v = _get(t, path)
        if v is not None:
            for k in keys:
                rc[k] = tuple(v) if isinstance(v, list) else v
    cycle = _get(t, _CATEGORICAL)
    if cycle:
        from cycler import cycler

        rc["axes.prop_cycle"] = cycler(color=list(cycle))
    return rc


def semantic_color(name: str, tokens: dict[str, Any] | None = None) -> str | None:
    """The colour token for one meaning (for example ``mode.CHARGING``), or ``None`` to let
    Matplotlib choose. One meaning keeps one colour in every figure (PRD 21.4 item 2)."""
    t = load_tokens() if tokens is None else tokens
    v = _get(t, f"{_SEMANTIC}.{name}")
    return str(v) if v is not None else None


def figure_kwargs(tokens: dict[str, Any] | None = None) -> dict[str, Any]:
    """Keyword arguments for ``Figure``."""
    t = load_tokens() if tokens is None else tokens
    size = _get(t, "size.chart.figure_in")
    return {"figsize": tuple(size) if size else _PLACEHOLDER_FIGSIZE_IN}


def write_mplstyle(out: Path, tokens: dict[str, Any] | None = None) -> Path:
    """Write the tokens as a Matplotlib style sheet (``plt.style.use(out)``)."""
    lines = []
    for k, v in rc_params(tokens).items():
        if k == "axes.prop_cycle":
            # '#' starts a comment in a style sheet; Matplotlib reads hex without it.
            colors = ", ".join(f"'{str(c).lstrip('#')}'" for c in v.by_key()["color"])
            lines.append(f"axes.prop_cycle: cycler('color', [{colors}])")
        else:
            val = ", ".join(str(x) for x in v) if isinstance(v, tuple) else str(v)
            lines.append(f"{k}: {val.lstrip('#') if str(k).endswith('color') else val}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    return out
