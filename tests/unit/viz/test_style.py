"""Token -> Matplotlib style converter (PRD 9.12, ADR 0024), tested with a dummy token file."""

import json

import matplotlib as mpl
import matplotlib.pyplot as plt
import pytest

from uavsim.viz import style

DUMMY = {
    "color": {
        "chart": {
            "background": {"$value": "#101010"},  # DTCG token object
            "text": "#eeeeee",  # plain value
            "grid": "#333333",
            "categorical": {"$value": ["#ff0000", "#00ff00"]},
        },
        "semantic": {"activity": {"charging": "#00aa00"}},
    },
    "font": {"size": {"chart": 9}},
    "size": {"chart": {"figure_in": [6, 4], "line_width": 1.5}},
}


def test_no_token_file_means_matplotlib_defaults(tmp_path):
    assert style.load_tokens(tmp_path / "missing.json") == {}
    assert style.rc_params({}) == {}
    assert style.semantic_color("activity.charging", {}) is None


def test_tokens_map_to_rc_params():
    rc = style.rc_params(DUMMY)
    assert rc["figure.facecolor"] == rc["axes.facecolor"] == "#101010"
    assert rc["text.color"] == "#eeeeee" and rc["grid.color"] == "#333333"
    assert rc["font.size"] == 9 and rc["lines.linewidth"] == 1.5
    assert rc["figure.figsize"] == (6, 4)
    assert rc["axes.prop_cycle"].by_key()["color"] == ["#ff0000", "#00ff00"]
    assert "axes.edgecolor" not in rc  # a missing token keeps the default
    with mpl.rc_context(rc):  # Matplotlib accepts every value
        assert mpl.rcParams["font.size"] == 9


def test_semantic_colour_and_figure_size():
    assert style.semantic_color("activity.charging", DUMMY) == "#00aa00"
    assert style.semantic_color("activity.queue", DUMMY) is None
    assert style.figure_kwargs(DUMMY) == {"figsize": (6, 4)}


def test_written_style_sheet_loads(tmp_path):
    out = style.write_mplstyle(tmp_path / "uavsim.mplstyle", DUMMY)
    with plt.style.context(str(out)):
        assert mpl.rcParams["font.size"] == 9
        assert mpl.colors.to_hex(mpl.rcParams["figure.facecolor"]) == "#101010"
        assert [
            mpl.colors.to_hex(c) for c in mpl.rcParams["axes.prop_cycle"].by_key()["color"]
        ] == ["#ff0000", "#00ff00"]


def test_token_file_must_be_an_object(tmp_path):
    p = tmp_path / "tokens.json"
    p.write_text(json.dumps([1, 2]))
    with pytest.raises(ValueError):
        style.load_tokens(p)


PRINT = {
    **DUMMY,
    "font": {"family": {"chart": "Barlow Semi Condensed"}, "size": {"chart": 8, "chart_tick": 7}},
    "size": {"chart": {"figure_in": [3.5, 2.4], "figure_wide_in": [7.16, 2.8], "hairline": 0.3}},
    "figure": {
        "series": {"dashes": [[], [4, 1.5]], "markers": ["o", "s"]},
        "hatch": {"activity": {"transit": "////"}},
        "output": {"fonttype": 42},
    },
}


def test_print_rules_map_to_rc_params():
    rc = style.rc_params(PRINT)
    assert rc["xtick.labelsize"] == rc["ytick.labelsize"] == 7 and rc["axes.labelsize"] == 8
    assert rc["grid.linewidth"] == 0.3 and rc["pdf.fonttype"] == 42
    assert rc["axes.prop_cycle"].by_key()["linestyle"] == ["-", (0, (4, 1.5))]
    assert style.figure_kwargs(PRINT, kind="wide") == {"figsize": (7.16, 2.8)}


def test_bundled_font_is_registered():
    assert "Barlow Semi Condensed" in style.register_fonts()
    rc = style.rc_params(PRINT)
    with mpl.rc_context(rc):
        found = mpl.font_manager.findfont(mpl.font_manager.FontProperties(family=rc["font.family"]))
    assert "BarlowSemiCondensed" in found


def test_series_styles_differ_in_ink_dash_and_marker():
    a, b = style.series_style(0, PRINT), style.series_style(1, PRINT)
    assert a == {"color": "#ff0000", "linestyle": "-", "marker": "o"}
    assert all(a[k] != b[k] for k in a)
    assert style.series_style(0, {}) == {"color": "C0"}
    assert style.hatch("activity.transit", PRINT) == "////"
    assert style.hatch("activity.task", PRINT) is None


def test_print_style_sheet_loads(tmp_path):
    out = style.write_mplstyle(tmp_path / "print.mplstyle", PRINT)
    with plt.style.context(str(out)):
        assert mpl.rcParams["pdf.fonttype"] == 42
        assert mpl.rcParams["axes.prop_cycle"].by_key()["linestyle"][0] == "-"
