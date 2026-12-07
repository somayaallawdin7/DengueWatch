import matplotlib.pyplot as plt

BLUE = "#257de0"
BLUE_LIGHT = "#9dc8f7"
ORANGE = "#f47230"
GREY = "#c2c2c2"
TEXT_COLOR = "#191919"
SECONDARY_TEXT_COLOR = "#666666"
GRID_COLOR = "#e7e7e7"
SERIES_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]


def apply_style():
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white",
        "figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight",
        "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.titlecolor": TEXT_COLOR,
        "axes.labelcolor": SECONDARY_TEXT_COLOR, "xtick.color": SECONDARY_TEXT_COLOR,
        "ytick.color": SECONDARY_TEXT_COLOR, "text.color": TEXT_COLOR,
        "axes.edgecolor": GREY, "axes.spines.top": False, "axes.spines.right": False,
        "axes.spines.left": False, "axes.grid": True, "axes.grid.axis": "y",
        "grid.color": GRID_COLOR, "grid.linewidth": 0.8,
        "lines.linewidth": 2, "legend.frameon": False,
    })
