import csv
from pathlib import Path

import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
SYSTEMS = {
    "messung_dlieber": "System 1",
    "messung_niliev": "System 2",
    "luhaupt": "System 3",
}


def read(folder):
    with (HERE / "results" / folder / "summary.csv").open(newline="") as f:
        return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]


runs = {name: read(folder) for folder, name in SYSTEMS.items()}
key = lambda r: (r["n"], r["element_bytes"], r["M_bytes"], r["B_bytes"])
ios = lambda r: r["reads"] + r["writes"]

# 1) Kontrolle: I/Os und Ebenen müssen auf allen Systemen identisch sein
base = {key(r): (ios(r), r["merge_levels"]) for r in runs["System 1"]}
for name, rows in runs.items():
    for r in rows:
        assert base.get(key(r), (ios(r), r["merge_levels"])) == (
            ios(r),
            r["merge_levels"],
        ), (name, key(r))

# 2) I/Os über n (System 1 steht für alle), B = 4 KiB, ausgewählte M
fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
for ax, elem in zip(axes, (4, 64)):
    for m in (64 * 1024, 256 * 1024, 4 * 1024**2):
        rows = sorted(
            (
                r
                for r in runs["System 1"]
                if r["element_bytes"] == elem
                and r["M_bytes"] == m
                and r["B_bytes"] == 4096
            ),
            key=lambda r: r["n"],
        )
        ax.plot(
            [r["n"] for r in rows],
            [ios(r) for r in rows],
            marker="o",
            label=f"M = {m // 1024} KiB",
        )
    ax.set(xscale="log", yscale="log", title=f"{elem}-Byte-Elemente", xlabel="n")
    ax.set_ylabel("I/Os (Reads + Writes)")
    ax.legend()
fig.savefig(HERE / "results" / "io_ueber_n.png", dpi=200)

# 3) Zeit gegen I/Os, alle Systeme, M = 256 KiB, B = 4 KiB
fig, ax = plt.subplots(figsize=(7, 6))
for name, rows in runs.items():
    for elem, marker in ((4, "o"), (64, "s")):
        sel = [
            r
            for r in rows
            if r["element_bytes"] == elem
            and r["M_bytes"] == 256 * 1024
            and r["B_bytes"] == 4096
        ]
        ax.scatter(
            [ios(r) for r in sel],
            [r["median_seconds"] for r in sel],
            marker=marker,
            label=f"{name}, {elem} B",
        )
ax.set(xscale="log", yscale="log", xlabel="I/Os", ylabel="Median der Laufzeit [s]")
ax.legend(fontsize=8)
fig.savefig(HERE / "results" / "zeit_gegen_io.png", dpi=200)
