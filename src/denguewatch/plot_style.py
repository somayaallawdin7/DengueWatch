import matplotlib.pyplot as plt

BLUE = "#257de0"
BLUE_LIGHT = "#9dc8f7"
ORANGE = "#f47230"
GREY = "#c2c2c2"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e7e7e7"
CATEGORICAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]


def apply_style():
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white",
        "figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight",
        "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.titlecolor": TEXT,
        "axes.labelcolor": TEXT_SECONDARY, "xtick.color": TEXT_SECONDARY,
        "ytick.color": TEXT_SECONDARY, "text.color": TEXT,
        "axes.edgecolor": GREY, "axes.spines.top": False, "axes.spines.right": False,
        "axes.spines.left": False, "axes.grid": True, "axes.grid.axis": "y",
        "grid.color": GRID, "grid.linewidth": 0.8,
        "lines.linewidth": 2, "legend.frameon": False,
    })
