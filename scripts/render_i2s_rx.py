"""Decode the six ModelSim VCD tracks independently and plot real transitions."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HALF_PS = 162760
WIDTHS = dict(bclk=1, rst_n=1, ws=1, sd=1, pcm_data=24, sample_valid=1)


def read_vcd(path):
    header, body = path.read_text("ascii").split("$enddefinitions $end")
    if "$timescale 1ps $end" not in " ".join(header.split()):
        raise ValueError("Expected ps timescale")
    keys = {}
    for line in header.splitlines():
        if line.startswith("$var "):
            _, _, width, key, name, *_ = line.split()
            if int(width) != WIDTHS[name]:
                raise ValueError(f"Unexpected width for {name}")
            keys[key] = name
    # Each half-cycle has an actual clock change. Preserve the final delta values.
    tracks = {name: [] for name in WIDTHS}
    values = {}
    tick = -1
    for line in body.splitlines() + ["#end"]:
        if line.startswith("#"):
            if tick >= 0:
                for name in tracks:
                    tracks[name].append(values[name])
            if line == "#end":
                break
            tick += 1
            if int(line[1:]) != tick * HALF_PS:
                raise ValueError(f"Off-grid event or missing clock at {line}")
        elif line and not line.startswith("$"):
            bits, key = line[1:].split() if line.startswith("b") else (line[0], line[1:])
            name = keys[key]
            if tick and (name in ("pcm_data", "sample_valid")) and not tick % 2:
                raise ValueError(f"{name} changed outside a rising edge")
            if tick % 2 and name in ("ws", "sd", "rst_n"):
                raise ValueError(f"Stimulus changed on rising edge: {name}")
            if set(bits.lower()) & {"x", "z"}:
                if tick or name not in ("pcm_data", "sample_valid"):
                    raise ValueError(f"Unknown {name} after initialization")
                values[name] = -1
            else:
                values[name] = int(bits, 2)
    return {k: np.array(v) for k, v in tracks.items()}


def verify(tracks, mem):
    np.testing.assert_array_equal(tracks["bclk"], np.arange(2 + 1035 * 128) % 2)
    # First rising edge is the startup reset. Reconstruct both payloads from SD.
    sampled = {name: data[3::2].reshape(1035, 64) for name, data in tracks.items()}
    expected_ws = np.broadcast_to(np.arange(64) >= 32, (1035, 64))
    np.testing.assert_array_equal(sampled["ws"], expected_ws)
    resets = np.ones((1035, 64), dtype=int)
    resets[0, :3] = resets[7, 10:12] = resets[9, 23] = 0
    np.testing.assert_array_equal(sampled["rst_n"], resets)
    weights = 1 << np.arange(23, -1, -1)
    left = sampled["sd"][:, 1:25] @ weights
    right = sampled["sd"][:, 33:57] @ weights
    np.testing.assert_array_equal(right, left ^ 0xFFFFFF)
    np.testing.assert_array_equal(left[11:], [int(s, 16) for s in mem.read_text("ascii").splitlines()])
    valid = np.zeros((1035, 64), dtype=int)
    valid[:, 24] = 1
    valid[[0, 7, 9], 24] = 0
    np.testing.assert_array_equal(sampled["sample_valid"], valid)
    np.testing.assert_array_equal(sampled["pcm_data"][valid == 1], left[valid[:, 24] == 1])
    np.testing.assert_array_equal(sampled["pcm_data"][resets == 0], 0)


def draw_panel(ax, tracks, frame, lo, hi, names, labels, title):
    # Zero is the falling edge driving WS low. Bit n is sampled at n + 0.5.
    ticks = np.arange(2 * lo, 2 * hi + 1)
    idx = 2 + frame * 128 + ticks
    x = ticks / 2
    ax.set_title(title, loc="left", color="#16374b", weight="bold", pad=12)
    ax.set(xlim=(lo, hi), ylim=(-0.6, len(names) + 0.42))
    ax.set_yticks(range(len(names)), names[::-1], fontfamily="monospace")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6)
    for i, name in enumerate(reversed(names)):
        v = tracks[name][idx]
        color = "#126959" if name in ("pcm_data", "sample_valid") else "#244f79"
        if name != "pcm_data":
            ax.step(x, i + (v - 0.5)*0.51, where="post", color=color, lw=1.55)
        else:
            edges = [0, *(np.flatnonzero(np.diff(v)) + 1), len(x)-1]
            for start, stop in zip(edges, edges[1:]):
                a, b = x[start], x[stop]
                ax.fill_between([a, b], i-0.32, i+0.32, color="#ddf3ed", edgecolor=color)
                ax.text((a+b)/2, i, f"{v[start]:06X}", ha="center", va="center",
                        family="monospace", color="#13453a")
    for at, label, align in labels:
        ax.axvline(at, color="#bb4917", lw=1, ls="--")
        ax.text(at, len(names)-0.05, label, ha=align, va="bottom", color="#953509",
                weight="bold", fontsize=9)
    ax.grid(axis="x", alpha=0.13)


def verify_and_render(folder, mem):
    tracks = read_vcd(folder / "i2s_rx.vcd")
    verify(tracks, mem)
    fig, (a, b) = plt.subplots(2, 1, figsize=(15, 7), layout="constrained")
    draw_panel(a, tracks, 11+55, -2, 34, ["bclk", "ws", "sd", "pcm_data", "sample_valid"],
               [(0, "WS ↓ ", "right"), (1.5, " D23 / MSB", "left"),
                (24.5, "D0 / LSB  →  sample_valid", "center"), (32, "WS ↑", "center")],
               "Left word   /   golden address 55   /   FCA63C = −219588")
    a.axvspan(1, 25, color="#258bad", alpha=0.07)
    a.axvspan(24.5, 25.5, color="#ffad36", alpha=0.23)
    for n in range(24):
        a.text(n+1.5, 2.39, str(tracks["sd"][2 + (11+55)*128 + 2*n + 3]),
               fontsize=8, ha="center", color="#244f79")
    a.set_xticks(range(-2, 35, 2))
    draw_panel(b, tracks, 7, 0, 96, ["rst_n", "ws", "pcm_data", "sample_valid"],
               [(10, "Reset", "center"), (24.5, "Discarded", "center"),
                (64, "Next WS ↓", "center"), (88.5, "Valid again", "center")],
               "Mid-word reset   /   frame 7 discarded   /   frame 8 recovered")
    b.axvspan(10, 12, color="#ffad36", alpha=0.23)
    b.set_xticks(range(0, 97, 8))
    b.set_xlabel("BCLK periods relative to the first left-slot WS transition in each panel")
    fig.savefig(folder / "waveform.png", dpi=145)
    plt.close(fig)
    return "VCD CHECK: 1035 stereo frames decoded; 1032 one-cycle pulses; 3 partial frames rejected"
