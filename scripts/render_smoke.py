"""Read the five ModelSim VCD tracks used by W2-T01 and capture a timing diagram."""

import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

WIDTHS = {"clk": 1, "rst_n": 1, "sample_in": 24, "extended": 25, "shifted": 25}


def read_tracks(path):
    text = path.read_text("ascii")
    header, changes = text.split("$enddefinitions $end")
    if not re.search(r"\$timescale\s+1\s*ps\s+\$end", header):
        raise ValueError("Expected ModelSim VCD in 1 ps units")
    keys = {}
    for line in header.splitlines():
        if line.startswith("$var "):
            _, _, bits, key, name, *_ = line.split()
            if WIDTHS[name] != int(bits):
                raise ValueError(f"Wrong width for {name}")
            keys[key] = name
    tracks = {name: [] for name in WIDTHS}
    for line in changes.splitlines():
        line = line.strip()
        if not line or line.startswith("$"):
            continue
        if line.startswith("#"):
            time = int(line[1:]) / 1000
            continue
        if line[0] in "bB":
            bits, key = line[1:].split()
        else:
            bits, key = line[0], line[1:]
        name = keys[key]
        width = WIDTHS[name]
        value = None
        if not set(bits.lower()) & {"x", "z"}:
            value = int(bits, 2)
            if width > 1 and value >= 1 << (width - 1):
                value -= 1 << width
        tracks[name].append((time, value))
    return tracks


def verify(tracks):
    if tracks["clk"] != [(i * 5, i % 2) for i in range(22)]:
        raise ValueError("Clock period or edge count mismatch")
    if tracks["rst_n"] != [(0, 0), (10, 1), (70, 0), (80, 1)]:
        raise ValueError("Reset sequence mismatch")
    for key in ("extended", "shifted"):
        if any(t and t % 10 != 5 for t, _ in tracks[key]):
            raise ValueError(f"{key} changed outside a rising edge")
    for t in range(5, 106, 10):
        state = {name: [v for at, v in changes if at <= t][-1]
                 for name, changes in tracks.items()}
        expected = state["sample_in"] if state["rst_n"] else 0
        if (state["extended"], state["shifted"]) != (expected, expected // 2):
            raise ValueError(f"VCD mismatch at {t} ns")


def render(folder, end):
    tracks = read_tracks(folder / "smoke.vcd")
    verify(tracks)
    fig, ax = plt.subplots(figsize=(16, 5.2), layout="constrained")
    ax.set_xlim(-0.3, end + 3)
    ax.set_ylim(-0.7, 5)
    ax.set_xticks(range(0, end, 5))
    ax.set_xlabel("Simulation time (ns)", labelpad=10)
    ax.set_title("W2-T01    /    Signed arithmetic    •    ModelSim VCD    •    1 ps resolution",
                 loc="left", weight="bold", pad=14, color="#143956")
    ax.set_yticks(range(4, -1, -1), WIDTHS.keys(), fontfamily="monospace", fontsize=12)
    ax.tick_params(length=0, pad=8)
    ax.spines[:].set_visible(False)
    for t in range(5, end, 10):
        ax.axvline(t, color="#aabcca", lw=0.8, ls="--")
    for y, (name, events) in zip(range(4, -1, -1), tracks.items()):
        color = "#165781" if y >= 2 else "#006b60"
        for i, (a, value) in enumerate(events):
            b = events[i + 1][0] if i + 1 < len(events) else end
            if name == "rst_n" and value == 0:
                ax.axvspan(a, b, color="#f1b05a", alpha=0.17)
            if WIDTHS[name] == 1:
                level = y + (value - 0.5) * 0.52
                ax.plot([a, b], [level, level], color=color, lw=1.8)
                if i:
                    ax.plot([a, a], [y-0.26, y+0.26], color=color, lw=1.8)
            else:
                for sign in (-1, 1):
                    ax.plot([a, a+0.32, b-0.32, b], [y, y+sign*0.3, y+sign*0.3, y],
                            color=color, lw=1.4)
                ax.text((a+b)/2, y, "X" if value is None else str(value),
                        color="#983f13" if value is None else "#102f40",
                        va="center", ha="center", family="monospace",
                        fontsize=8 if b-a < 6 else 10)
    ax.text(0, 4.65, "Amber = synchronous reset asserted     |     Dashed lines = rising edges"
            "     |     Buses = signed decimal     |     X = unknown", color="#435f74")
    fig.savefig(folder / "waveform.png", dpi=135)
    plt.close(fig)
    return "VCD CHECK: 11/11 rising edges matched; synchronous reset and registered hold verified"
