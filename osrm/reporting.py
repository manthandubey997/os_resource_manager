"""Reporting: text tables, Gantt rendering, CSV export, matplotlib charts, terminal-style PNGs."""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

PALETTE = ["#2f6fdb", "#e0833a", "#2e9d6b", "#b04fd1", "#d24d57", "#6b7280", "#17a2b8"]


def table(headers, rows):
    rows = [[str(c) for c in r] for r in rows]
    headers = [str(h) for h in headers]
    widths = [max([len(h)] + [len(r[i]) for r in rows]) for i, h in enumerate(headers)]
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    fmt = lambda r: "| " + " | ".join(c.ljust(w) for c, w in zip(r, widths)) + " |"
    return "\n".join([sep, fmt(headers), sep] + [fmt(r) for r in rows] + [sep])


def md_table(headers, rows):
    out = ["| " + " | ".join(map(str, headers)) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(map(str, r)) + " |" for r in rows]
    return "\n".join(out)


def render_gantt(gantt, width=76):
    """ASCII Gantt chart, wrapped to `width` columns."""
    chunks, bar, times, cur = [], "|", "", 0
    for pid, s, e in gantt:
        w = max(len(pid) + 2, 4)
        if cur and cur + w + 1 > width:
            chunks.append(bar + "\n" + times + str(s))
            bar, times, cur = "|", "", 0
        bar += pid.center(w) + "|"
        times += str(s).ljust(w + 1)
        cur += w + 1
    chunks.append(bar + "\n" + times + str(gantt[-1][2]))
    return "\n".join(chunks)


def save_csv(path, headers, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def _finish(fig, ax, title, xlabel, ylabel, path, legend=True):
    ax.set_title(title, fontsize=12, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    if legend:
        ax.legend(frameon=False, fontsize=8)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def grouped_bar(categories, series, title, xlabel, ylabel, path, annotate=True):
    """series = {label: [value per category]}"""
    fig, ax = plt.subplots(figsize=(8, 4.2))
    n = len(series)
    width = 0.8 / n
    for k, (label, vals) in enumerate(series.items()):
        xs = [i + (k - (n - 1) / 2) * width for i in range(len(categories))]
        bars = ax.bar(xs, vals, width, label=label, color=PALETTE[k % len(PALETTE)])
        if annotate:
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{v:g}",
                        ha="center", va="bottom", fontsize=6.5)
    ax.set_xticks(range(len(categories)))
    ax.set_xticklabels(categories, fontsize=8)
    _finish(fig, ax, title, xlabel, ylabel, path)


def line_chart(xs, series, title, xlabel, ylabel, path):
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    for k, (label, ys) in enumerate(series.items()):
        ax.plot(xs, ys, marker="o", label=label, color=PALETTE[k % len(PALETTE)], linewidth=1.8)
    ax.set_xticks(list(xs))
    _finish(fig, ax, title, xlabel, ylabel, path)


def gantt_chart(gantt, title, path):
    fig, ax = plt.subplots(figsize=(8, 2.6))
    pids = sorted({g[0] for g in gantt if g[0] != "IDLE"})
    for pid, s, e in gantt:
        if pid == "IDLE":
            continue
        y = pids.index(pid)
        ax.barh(y, e - s, left=s, color=PALETTE[y % len(PALETTE)], edgecolor="white")
    ax.set_yticks(range(len(pids)))
    ax.set_yticklabels(pids)
    ax.invert_yaxis()
    _finish(fig, ax, title, "Time units", "Process", path, legend=False)


def render_terminal_png(text, path, title="terminal"):
    """Draw captured program output as a terminal-style image (rendered from real output)."""
    lines = text.rstrip("\n").split("\n")
    longest = max(len(l) for l in lines) if lines else 40
    fig_w = min(max(7, longest * 0.085 + 0.6), 14)
    fig_h = 0.38 + 0.175 * (len(lines) + 1)
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor="#1e1e2e")
    fig.text(0.012, 1 - 0.18 / fig_h, f"●  ● ●   {title}", color="#9aa0b4", fontsize=7.5,
             family="DejaVu Sans Mono", va="center")
    y = 1 - 0.42 / fig_h
    for line in lines:
        fig.text(0.012, y, line, color="#d8dee9", fontsize=7, family="DejaVu Sans Mono", va="top")
        y -= 0.175 / fig_h
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=140, facecolor=fig.get_facecolor())
    plt.close(fig)
