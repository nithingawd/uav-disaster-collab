"""Matplotlib style for uavsim figures, generated from design tokens (PRD 9.12, 21.4 item 15).

This is the only Python module allowed to hold styling values, and it holds none of its
own: everything comes from Impeccable's ``frontend/src/design/tokens.json``. Until that
file exists, Matplotlib defaults apply (plus the debug map's figure-size placeholder).

The token paths read here are the contract with Phase 8B (ADR 0024, extended in 8B.11 for
print figures: ``docs/design/shape/figures.md``). Each value may be plain or a DTCG token
object (``{"$value": ...}``). A missing path keeps the Matplotlib default, so the converter
works with a partial token file.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any, Literal

from matplotlib import font_manager
from matplotlib.typing import RcKeyType

TOKENS_PATH = Path(__file__).resolve().parents[3] / "frontend" / "src" / "design" / "tokens.json"
FONTS_DIR = Path(__file__).resolve().parent / "fonts"

# Engineering placeholder for the 10 km debug map when no size token exists.
_PLACEHOLDER_FIGSIZE_IN = (10.0, 10.0)

# token path -> rcParams keys it sets (ADR 0024).
_RC: dict[str, tuple[RcKeyType, ...]] = {
    "color.chart.background": ("figure.facecolor", "axes.facecolor", "savefig.facecolor"),
    "color.chart.text": ("text.color", "axes.labelcolor", "xtick.color", "ytick.color"),
    "color.chart.axis": ("axes.edgecolor",),
    "color.chart.grid": ("grid.color",),
    "font.size.chart": ("font.size", "axes.labelsize"),
    "font.size.chart_tick": ("xtick.labelsize", "ytick.labelsize", "legend.fontsize"),
    "size.chart.figure_in": ("figure.figsize",),
    "size.chart.line_width": ("lines.linewidth",),
    "size.chart.hairline": ("grid.linewidth", "hatch.linewidth"),
    "size.chart.axis_width": ("axes.linewidth", "xtick.major.width", "ytick.major.width"),
    "size.chart.tick_length": ("xtick.major.size", "ytick.major.size"),
    "size.chart.marker": ("lines.markersize",),
    "size.chart.dpi": ("savefig.dpi",),
    "figure.axes.grid": ("axes.grid",),
    "figure.axes.top_right": ("axes.spines.top", "axes.spines.right"),
    "figure.legend.frame": ("legend.frameon",),
    "figure.errorbar.capsize": ("errorbar.capsize",),
    "figure.image.cmap": ("image.cmap",),
    "figure.output.fonttype": ("pdf.fonttype", "ps.fonttype"),
}
_CATEGORICAL = "color.chart.categorical"
_DASHES = "figure.series.dashes"
_MARKERS = "figure.series.markers"
_SEMANTIC = "color.semantic"
_FIGSIZE = {"single": "figure_in", "wide": "figure_wide_in", "map": "figure_map_in"}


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


def _t(tokens: dict[str, Any] | None) -> dict[str, Any]:
    return load_tokens() if tokens is None else tokens


@cache
def register_fonts(fonts_dir: Path = FONTS_DIR) -> tuple[str, ...]:
    """Register the bundled TTF faces (Matplotlib cannot read the console's woff2)."""
    names = []
    for f in sorted(fonts_dir.glob("*.ttf")):
        font_manager.fontManager.addfont(str(f))
        names.append(font_manager.FontProperties(fname=f).get_name())
    return tuple(dict.fromkeys(names))


def linestyle(dashes: list[float]) -> str | tuple[int, tuple[float, ...]]:
    """A dash token (on/off lengths in line widths; empty = solid) as a Matplotlib style."""
    return (0, tuple(dashes)) if dashes else "-"


def rc_params(tokens: dict[str, Any] | None = None) -> dict[RcKeyType, Any]:
    """Matplotlib rcParams from the tokens (empty = Matplotlib defaults)."""
    t = _t(tokens)
    rc: dict[RcKeyType, Any] = {}
    for path, keys in _RC.items():
        v = _get(t, path)
        if v is not None:
            for k in keys:
                rc[k] = tuple(v) if isinstance(v, list) else v
    family = _get(t, "font.family.chart")
    if family:
        register_fonts()
        # DejaVu Sans ships with Matplotlib: the glyph fallback if the face is missing.
        rc["font.family"] = [family, "DejaVu Sans"]
    cycle = _get(t, _CATEGORICAL)
    if cycle:
        from cycler import cycler

        c = cycler(color=list(cycle))
        dashes = _get(t, _DASHES)
        if dashes and len(dashes) == len(cycle):
            c = c + cycler(linestyle=[linestyle(d) for d in dashes])
        rc["axes.prop_cycle"] = c
    return rc


def series_style(i: int, tokens: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ink, line style and marker of series ``i``: every series differs in all three, so
    the figures read in grayscale (figures.md section 3). Series 0 is the proposed method."""
    t = _t(tokens)
    out: dict[str, Any] = {}
    for key, path in (("color", _CATEGORICAL), ("linestyle", _DASHES), ("marker", _MARKERS)):
        seq = _get(t, path)
        if seq:
            v = seq[i % len(seq)]
            out[key] = linestyle(v) if key == "linestyle" else v
    out.setdefault("color", f"C{i % 10}")
    return out


def semantic_color(name: str, tokens: dict[str, Any] | None = None) -> str | None:
    """The colour token for one meaning (for example ``mode.CHARGING``), or ``None`` to let
    Matplotlib choose. One meaning keeps one colour in every figure (PRD 21.4 item 2)."""
    v = _get(_t(tokens), f"{_SEMANTIC}.{name}")
    return str(v) if v is not None else None


def hatch(name: str, tokens: dict[str, Any] | None = None) -> str | None:
    """Fill pattern for one meaning (for example ``activity.transit``)."""
    v = _get(_t(tokens), f"figure.hatch.{name}")
    return str(v) if v else None


def alpha(name: str, tokens: dict[str, Any] | None = None) -> float | None:
    """Opacity for one role (for example ``seed`` dots behind an estimate)."""
    v = _get(_t(tokens), f"figure.alpha.{name}")
    return float(v) if v is not None else None


def size(name: str, tokens: dict[str, Any] | None = None) -> float | None:
    """A chart size token (``size.chart.<name>``), for example ``label_offset_pt``."""
    v = _get(_t(tokens), f"size.chart.{name}")
    return float(v) if v is not None else None


def figure_kwargs(
    tokens: dict[str, Any] | None = None, kind: Literal["single", "wide", "map"] = "single"
) -> dict[str, Any]:
    """Keyword arguments for ``Figure``: single column, double column or the debug map."""
    t = _t(tokens)
    fs = _get(t, f"size.chart.{_FIGSIZE[kind]}") or _get(t, "size.chart.figure_in")
    return {"figsize": tuple(fs) if fs else _PLACEHOLDER_FIGSIZE_IN}


def write_mplstyle(out: Path, tokens: dict[str, Any] | None = None) -> Path:
    """Write the tokens as a Matplotlib style sheet (``plt.style.use(out)``)."""
    lines = []
    for k, v in rc_params(tokens).items():
        if k == "axes.prop_cycle":
            # '#' starts a comment in a style sheet; Matplotlib reads hex without it.
            parts = [
                f"cycler('{key}', {[str(x).lstrip('#') for x in vals]!r})"
                if key == "color"
                else f"cycler('{key}', {vals!r})"
                for key, vals in v.by_key().items()
            ]
            lines.append(f"axes.prop_cycle: {' + '.join(parts)}")
        else:
            val = ", ".join(str(x) for x in v) if isinstance(v, tuple | list) else str(v)
            lines.append(f"{k}: {val.lstrip('#') if str(k).endswith('color') else val}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    return out
