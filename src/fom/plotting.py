"""Plot one panel per sojourn-time distribution or weight dispersion."""
from collections import defaultdict

import numpy as np
from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scipy.signal import savgol_filter

from .design import GAMMA_FIGURES, points, series_name

POLICY_STYLE = {
    "RCP": ("#6899B5", "s"), "GRD": ("#B27A00", "h"),
    "BAT": ("#D55E00", "*"), "HG": ("#655043", "x"),
    "SAM+": ("#007C66", "o"), "COL+": ("#834A99", "X"),
}
SWEEP_STYLE = (("#125C9C", "o"), ("#DC6B16", "^"), ("#007A68", "s"),
               ("#824B9C", "D"), ("#A5314F", "X"))
X_LABELS = {4: "l_m", 5: r"\sigma", 6: r"\Delta", 8: "A", 9: "m"}


def curves(number, rows):
    """Average per-instance ECRs, then apply the paper's display convention."""
    values = defaultdict(dict)
    for row in rows:
        key = row["panel"], row["series"], row["x"]
        if row["instance"] in values[key]:
            raise ValueError(f"Duplicate observation for {key}")
        values[key][row["instance"]] = row["ratio"]

    grid = defaultdict(list)
    for p in points(number):
        for name in p.case.algorithms:
            grid[p.panel, series_name(number, p.case, name)].append(p.x)

    expected = set(range(1, rows[0]["instances"] + 1)) if rows else set()
    for (panel, series), xs in grid.items():
        ys = []
        for x in xs:
            sample = values.pop((panel, series, x), {})
            if not sample or sample.keys() != expected or not np.isfinite(list(sample.values())).all():
                raise ValueError(f"Incomplete results for {panel}, {series}, x={x}")
            ys.append(float(f"{np.mean(list(sample.values())):.3f}"))
        if number not in GAMMA_FIGURES:
            ys = savgol_filter(ys, 5, 2)
        yield panel, series, xs, ys
    if values:
        raise ValueError(f"Unexpected observations for Figure {number}")


def panel_title(number, column):
    if number == 6:
        return rf"Discrete uniform, $\mu=5$, $\sigma={(1, 3, 5)[column]}$"
    distribution = ("Geometric", "Discrete uniform", "Poisson")[column]
    d = "" if number in (3, 7) else rf", $D^{'GUP'[column]}=10$"
    spread = r", $\Delta=1$" if column == 1 else ""
    return distribution + d + spread


def plot(number, rows, folder, extension):
    panels = defaultdict(list)
    for panel, series, x, y in curves(number, rows):
        panels[panel].append((series, x, y))

    with rc_context({"pdf.fonttype": 42, "axes.formatter.useoffset": False}):
        for col, letter in enumerate("abc"):
            panel = f"{number}{letter}"
            fig = Figure(figsize=(6.4, 4.65))
            FigureCanvasAgg(fig)
            ax = fig.add_axes([.14, .27, .825, .61])
            for i, (series, xs, ys) in enumerate(panels[panel]):
                if number in GAMMA_FIGURES:
                    color, marker = SWEEP_STYLE[i]
                    label = "$" + series.replace("sigma", r"\sigma") + "$"
                else:
                    color, marker = POLICY_STYLE[series]
                    label = series
                ax.plot(xs, ys, marker=marker, color=color, label=label,
                        markersize=5.5, linewidth=1.7)
            xlabel = r"\gamma" if number in GAMMA_FIGURES else X_LABELS.get(number, "D^" + "GUP"[col])
            ax.set_xlabel("$" + xlabel + "$", fontsize=13)
            ax.set_ylabel("Empirical competitive ratio", fontsize=12)
            ax.set_title(f"({letter})  " + panel_title(number, col), fontsize=13, pad=12)
            ax.set_xticks(np.arange(.5, 5.5, .5) if number == 5 else xs)
            ax.spines[["right", "top"]].set_visible(False)
            ax.set_axisbelow(True)
            ax.grid(axis="y", color="#DEE6EC", linewidth=.8)
            handles, labels = ax.get_legend_handles_labels()
            fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(.5, .024),
                       ncol=len(handles), frameon=False, fontsize=10, columnspacing=1.15,
                       handlelength=1.5, handletextpad=.5)
            fig.savefig(folder / f"figure-{panel}.{extension}", dpi=180)
            fig.clear()
