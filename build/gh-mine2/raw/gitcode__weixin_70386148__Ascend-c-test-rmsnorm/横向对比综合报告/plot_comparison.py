#!/usr/bin/env python3
"""Generate the figures used by the seven-language RMSNorm comparison report."""

from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/rmsnorm-mpl-cache")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.lines import Line2D


ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "comparison_data.json").read_text(encoding="utf-8"))
ROWS = DATA["implementations"]
CODE_DATA = json.loads((ROOT / "code_composition.json").read_text(encoding="utf-8"))
FONT_FILE = ROOT.parent / "横向对比帕累托图" / "wqy-microhei.ttc"

if FONT_FILE.exists():
    font_manager.fontManager.addfont(str(FONT_FILE))
    FONT = font_manager.FontProperties(fname=str(FONT_FILE)).get_name()
    plt.rcParams["font.family"] = FONT
plt.rcParams.update({
    "axes.unicode_minus": False,
    "figure.facecolor": "#F6F8FC",
    "axes.facecolor": "#FFFFFF",
    "axes.edgecolor": "#D8DEE9",
    "axes.labelcolor": "#263247",
    "xtick.color": "#526078",
    "ytick.color": "#263247",
    "text.color": "#18243A",
    "font.size": 10,
})

COLORS = {
    "Triton-Ascend": "#2F80ED",
    "Ascend C Basic": "#F2994A",
    "Ascend C Tensor API": "#EB5757",
    "CANNBot-DSL": "#56CCF2",
    "CATLASS C++": "#9B51E0",
    "CATLASS DSL": "#6FCF97",
    "PyPTO": "#F2C94C",
}
MARKERS = {
    "Native": "o",
    "Native Low-level": "s",
    "Official Interop": "D",
    "Hybrid Hot Path": "X",
}


def polish(ax, grid_axis="x"):
    ax.grid(axis=grid_axis, color="#E7ECF3", linewidth=0.9)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def save(fig, name):
    fig.savefig(ROOT / name, dpi=240, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)


def performance_overview():
    rows = [r for r in ROWS if r["label"] != "PyPTO Pro"]
    labels = [r["label"] for r in rows]
    y = np.arange(len(rows))
    v5 = [r["v5_pct"] for r in rows]
    v4 = [r["v4_pct"] for r in rows]

    fig, ax = plt.subplots(figsize=(12.8, 7.2))
    ax.barh(y + 0.18, v5, height=0.32, color=[COLORS[r["family"]] for r in rows], label="V5 主用例")
    ax.barh(y - 0.18, v4, height=0.32, color="#CAD3E2", edgecolor="#91A0B7", label="V4 decode")
    ax.axvline(95, color="#D64550", linestyle="--", linewidth=1.5, label="95% 达标线")
    for i, (a, b, row) in enumerate(zip(v5, v4, rows)):
        ax.text(a + 1.4, i + 0.18, f"{a:.1f}%", va="center", fontsize=9, weight="bold")
        ax.text(b + 1.4, i - 0.18, f"{b:.1f}%", va="center", fontsize=9, color="#607089")
        if row["implementation_class"] in ("Official Interop", "Hybrid Hot Path"):
            ax.text(3, i + 0.18, "Interop" if "Official" in row["implementation_class"] else "Hybrid",
                    va="center", color="white", fontsize=8, weight="bold")
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 142)
    ax.set_xlabel("性能（% of BuiltIn，越高越好）")
    ax.set_title("RMSNorm 性能总览", fontsize=18, weight="bold", loc="left", pad=18)
    ax.text(0, 1.02, "V5 = (8192,4096) bf16；V4 = (1,22528) bf16；CATLASS C++ 最终值为混合热路径",
            transform=ax.transAxes, color="#607089")
    polish(ax)
    ax.legend(frameon=False, ncol=3, loc="lower right")
    save(fig, "01_performance_overview.png")


def efficiency_map():
    fig, ax = plt.subplots(figsize=(12.8, 7.6))
    for row in ROWS:
        size = 170 if row["dev_hours"] is None else 80 + row["dev_hours"] * 18
        color = COLORS[row["family"]]
        marker = MARKERS[row["implementation_class"]]
        ax.scatter(row["loc"], row["v5_pct"], s=size, marker=marker, color=color,
                   edgecolor="#FFFFFF", linewidth=1.7, alpha=0.92, zorder=3)
        dx, dy = 28, 2.0
        if row["label"] == "PyPTO Pro": dx, dy = 34, -5.0
        if row["label"] == "Ascend C Basic": dx, dy = 32, -13.0
        if row["label"] == "Ascend C Tensor API": dx, dy = 48, 10.0
        if row["label"] == "CATLASS C++ (Hybrid)": dx, dy = 35, -6.0
        ax.annotate(row["label"], (row["loc"], row["v5_pct"]), xytext=(dx, dy),
                    textcoords="offset points", fontsize=9, weight="bold",
                    arrowprops=dict(arrowstyle="-", color="#AAB5C5", lw=0.8))
    py = [r for r in ROWS if r["family"] == "PyPTO"]
    ax.plot([r["loc"] for r in py], [r["v5_pct"] for r in py], color=COLORS["PyPTO"],
            linestyle="--", linewidth=1.5, alpha=0.8, zorder=2)
    ax.axhline(95, color="#D64550", linestyle="--", linewidth=1.4)
    ax.text(2080, 96.5, "95% 达标线", ha="right", color="#D64550", fontsize=9)
    ax.set_xlim(0, 2200)
    ax.set_ylim(0, 140)
    ax.set_xlabel("核心交付文件物理行数（LOC，越少越好）")
    ax.set_ylabel("V5 性能（% of BuiltIn，越高越好）")
    ax.set_title("开发规模 × 性能 × 实现类型", fontsize=18, weight="bold", loc="left", pad=18)
    ax.text(0, 1.02, "气泡大小表示总开发耗时；PyPTO Tensor/Pro 连线展示同一产品栈的抽象成本",
            transform=ax.transAxes, color="#607089")
    polish(ax, "both")
    legend = [Line2D([0], [0], marker=m, color="none", markerfacecolor="#607089",
                     markeredgecolor="white", markersize=10, label=k) for k, m in MARKERS.items()]
    ax.legend(handles=legend, frameon=False, loc="lower right")
    save(fig, "02_efficiency_map.png")


def tuning_paths():
    fig, axes = plt.subplots(2, 4, figsize=(17, 9.4), sharey=True)
    for ax, row in zip(axes.flat, ROWS):
        vals = [x["pct"] for x in row["tuning"]]
        stages = [x["stage"] for x in row["tuning"]]
        x = np.arange(len(vals))
        color = COLORS[row["family"]]
        ax.plot(x, vals, color=color, linewidth=2.5, marker="o", markersize=7)
        ax.fill_between(x, vals, alpha=0.09, color=color)
        ax.axhline(95, color="#D64550", linestyle="--", linewidth=1)
        for i, value in enumerate(vals):
            ax.text(i, value + 4, f"{value:g}%", ha="center", fontsize=8, weight="bold")
        ax.set_xticks(x, stages, rotation=24, ha="right", fontsize=8)
        ax.set_title(row["label"], fontsize=11, weight="bold", color=color)
        ax.set_ylim(0, 115)
        polish(ax, "y")
    axes[0, 2].set_ylim(0, 115)
    axes[0, 0].set_ylabel("% of BuiltIn")
    axes[1, 0].set_ylabel("% of BuiltIn")
    fig.suptitle("主要调优阶段：不仅保留成功路径，也保留证伪与回退", fontsize=18, weight="bold", x=0.06, ha="left")
    fig.text(0.06, 0.94, "轮次按“假设—改动—测量—结论”计；PyPTO Pro 与 Tensor 使用不同历史同窗协议，仅作内部趋势对照",
             color="#607089")
    fig.tight_layout(rect=(0.03, 0.03, 0.99, 0.92))
    save(fig, "03_tuning_paths.png")


def experience_heatmap():
    rows = [r for r in ROWS if r["scores"] is not None]
    weights = np.array(DATA["meta"]["experience_weights"])
    score_matrix = np.array([r["scores"] for r in rows])
    totals = score_matrix @ weights
    matrix = np.column_stack([score_matrix, totals])
    labels = ["PyPTO" if r["family"] == "PyPTO" else r["label"] for r in rows]
    dims = ["环境\n5%", "资料\n10%", "设计实现\n25%", "精度调试\n15%", "算子调优\n25%", "泛化性\n20%", "加权总分"]
    fig, ax = plt.subplots(figsize=(13.2, 7.0))
    im = ax.imshow(matrix, cmap="RdYlGn", vmin=3.5, vmax=10, aspect="auto")
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            value = matrix[i, j]
            ax.text(j, i, f"{value:.1f}", ha="center", va="center",
                    color="white" if value < 5.2 or value > 8.7 else "#263247", weight="bold")
    ax.set_xticks(np.arange(len(dims)), dims)
    ax.set_yticks(np.arange(len(labels)), labels)
    ax.axvline(5.5, color="#FFFFFF", linewidth=4)
    ax.set_title("六维开发体验热力图", fontsize=18, weight="bold", loc="left", pad=18)
    ax.text(0, 1.02, "保留各体验报告原始分项分；按评测方案 5/10/25/15/25/20% 统一重算总分",
            transform=ax.transAxes, color="#607089")
    for side in ax.spines.values(): side.set_visible(False)
    cbar = fig.colorbar(im, ax=ax, shrink=0.82, pad=0.025)
    cbar.set_label("10 分制")
    save(fig, "04_experience_heatmap.png")


def fidelity_chart():
    rows = ROWS
    y = np.arange(len(rows))
    fig, ax = plt.subplots(figsize=(12.8, 7.2))
    colors = [COLORS[r["family"]] for r in rows]
    bars = ax.barh(y, [r["fidelity"] for r in rows], color=colors, height=0.58)
    for bar, row in zip(bars, rows):
        ax.text(row["fidelity"] + 0.12, bar.get_y() + bar.get_height()/2,
                f'{row["fidelity"]:.1f}  {row["implementation_class"]}', va="center", fontsize=9, weight="bold")
    ax.set_yticks(y, [r["label"] for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 11.7)
    ax.set_xlabel("实现代表性（10 分制）")
    ax.set_title("目标语言/API 对 RMSNorm 热路径的覆盖程度", fontsize=18, weight="bold", loc="left", pad=18)
    ax.text(0, 1.02, "Host 侧 Torch/DLPack/ACL 启动不扣分；目标抽象之外的热路径计算按程度扣分",
            transform=ax.transAxes, color="#607089")
    polish(ax)
    save(fig, "05_implementation_fidelity.png")


def code_composition():
    rows = CODE_DATA["implementations"]
    category_labels = CODE_DATA["method"]["categories"]
    categories = list(category_labels)
    semantic_categories = [c for c in categories if c != "structure_docs"]
    category_colors = {
        "core_math": "#D64550",
        "data_movement": "#2F80ED",
        "scheduling_memory": "#9B51E0",
        "generality_safety": "#27AE60",
        "host_dispatch": "#F2994A",
        "structure_docs": "#B9C2D0",
    }
    labels = [r["label"] for r in rows]
    y = np.arange(len(rows))
    fig, (ax_abs, ax_pct) = plt.subplots(1, 2, figsize=(18, 8.2), gridspec_kw={"width_ratios": [1.15, 1]})

    left = np.zeros(len(rows))
    for category in categories:
        values = np.array([r["counts"][category] for r in rows])
        ax_abs.barh(y, values, left=left, color=category_colors[category], height=0.64,
                    label=category_labels[category])
        left += values
    for i, total in enumerate(left):
        ax_abs.text(total + 22, i, f"{int(total)}", va="center", fontsize=9, weight="bold")
    ax_abs.set_yticks(y, labels)
    ax_abs.invert_yaxis()
    ax_abs.set_xlabel("核心交付文件物理行数")
    ax_abs.set_title("代码规模：绝对 LOC", fontsize=14, weight="bold", loc="left")
    polish(ax_abs)

    left = np.zeros(len(rows))
    for category in semantic_categories:
        values = np.array([
            100.0 * r["counts"][category] / r["semantic_loc"] if r["semantic_loc"] else 0
            for r in rows
        ])
        ax_pct.barh(y, values, left=left, color=category_colors[category], height=0.64)
        left += values
    ax_pct.set_yticks(y, labels)
    ax_pct.invert_yaxis()
    ax_pct.set_xlim(0, 100)
    ax_pct.set_xlabel("可识别责任代码占比（%）")
    ax_pct.set_title("开发者注意力：责任构成", fontsize=14, weight="bold", loc="left")
    polish(ax_pct)

    handles, legend_labels = ax_abs.get_legend_handles_labels()
    fig.legend(handles, legend_labels, frameon=False, ncol=3, loc="lower center",
               bbox_to_anchor=(0.5, 0.015))
    fig.suptitle("核心交付代码构成：写了多少，代码花在哪里",
                 fontsize=18, weight="bold", x=0.06, ha="left")
    fig.text(0.06, 0.935,
             "每行按主责任唯一归类；右图排除注释、空行、纯声明与语法结构，表示源码维护负担而非运行时指令占比",
             color="#607089")
    fig.tight_layout(rect=(0.03, 0.08, 0.99, 0.91))
    save(fig, "06_code_composition.png")


if __name__ == "__main__":
    performance_overview()
    efficiency_map()
    tuning_paths()
    experience_heatmap()
    fidelity_chart()
    code_composition()
    print("generated 6 figures in", ROOT)
