#!/usr/bin/env python3
"""Build a reproducible, line-level code-responsibility inventory.

The classifier is deliberately conservative: explicit framework/API calls are
classified first, while declarations and syntax-only lines remain "structure".
Every physical line is counted exactly once, so totals reconcile with the LOC
figures used by the report.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path


REPORT_DIR = Path(__file__).resolve().parent
REPO_ROOT = REPORT_DIR.parent

CATEGORIES = {
    "core_math": "核心计算",
    "data_movement": "数据搬运",
    "scheduling_memory": "调度与存储管理",
    "generality_safety": "泛化与边界处理",
    "host_dispatch": "Host与派发",
    "structure_docs": "结构与说明",
}

IMPLEMENTATIONS = [
    {
        "label": "Triton-Ascend",
        "files": ["Triton-Ascend/1-源代码/rmsnorm.py"],
        "host_ranges": {"Triton-Ascend/1-源代码/rmsnorm.py": [[80, 120]]},
    },
    {
        "label": "Ascend C Basic",
        "files": ["Ascend-C-Basic/1-源代码/rmsnorm_basic.asc"],
        "host_ranges": {"Ascend-C-Basic/1-源代码/rmsnorm_basic.asc": [[659, 789]]},
    },
    {
        "label": "Ascend C Tensor API",
        "files": ["AscendC-TensorAPI/1-源代码/rmsnorm_tensor.asc"],
        "host_ranges": {"AscendC-TensorAPI/1-源代码/rmsnorm_tensor.asc": [[707, 852]]},
    },
    {
        "label": "CANNBot-DSL",
        "files": ["CANNBot-DSL/1-源代码/rmsnorm.py"],
        "host_ranges": {"CANNBot-DSL/1-源代码/rmsnorm.py": [[597, 652]]},
    },
    {
        "label": "CATLASS C++ (Hybrid)",
        "files": [
            "CATLASS-CPP/1-源代码/rmsnorm_tile.hpp",
            "CATLASS-CPP/1-源代码/rmsnorm_block.hpp",
            "CATLASS-CPP/1-源代码/rmsnorm_kernel.hpp",
            "CATLASS-CPP/1-源代码/rmsnorm_catlass.cpp",
        ],
        "host_ranges": {"CATLASS-CPP/1-源代码/rmsnorm_catlass.cpp": [[1, 205]]},
    },
    {
        "label": "CATLASS DSL",
        "files": ["CATLASS-DSL/1-源代码/rmsnorm.py"],
        "host_ranges": {"CATLASS-DSL/1-源代码/rmsnorm.py": [[1946, 2039]]},
    },
    {
        "label": "PyPTO Tensor",
        "files": ["PyPTO/1-源代码/rmsnorm_tensor_base.py"],
        "host_ranges": {"PyPTO/1-源代码/rmsnorm_tensor_base.py": [[155, 195]]},
    },
    {
        "label": "PyPTO Pro",
        "files": ["PyPTO/1-源代码/rmsnorm_pro.py"],
        "host_ranges": {"PyPTO/1-源代码/rmsnorm_pro.py": [[839, 902]]},
    },
]

COMMENT_OR_STRUCTURE = re.compile(
    r"^\s*(?:$|#|//|/\*|\*|\*/|\"\"\"|'''|import\b|from\b|using\b|namespace\b|"
    r"template\b|class\b|struct\b|def\b|@|[{}();,]+$|__all__\b)"
)
DATA_MOVEMENT = re.compile(
    r"\b(?:load|store|data_copy|datacopy|copy|assemble|view|reshape|reinterpret|"
    r"tensor_view|tile_view|gm_to_ub|ub_to_gm|read|write)\b|"
    r"loadalign|storealign|rowscopy|copyin|copyout|setglobalbuffer|getphyaddr|getvalue|setvalue",
    re.I,
)
CORE_MATH = re.compile(
    r"\b(?:sum|reduce|rsqrt|sqrt|exp|log|mul|add|div|cast|vcadd|vadd|vmul|vconv|"
    r"vexp|vln|reciprocal|mean|square|muls|adds|mul_add_dst|duplicate|full)\b|"
    r"\b(?:var|mean|rstd|norm|weighted|sumsq|inv_n|x2\w*|acc|v|t|l)\s*=.*[+*/-]",
    re.I,
)
SCHEDULING_MEMORY = re.compile(
    r"\b(?:program_id|block_idx|block_num|grid|pipe|queue|event|barrier|sync|lock|"
    r"unlock|set_flag|wait_flag|vector_function|ub\b|register|buffer|"
    r"workspace|set_vec_tile|set_pass_options|loop\b|unroll|num_warps|num_stages)\b",
    re.I,
)
SCHEDULING_MEMORY_EXTRA = re.compile(
    r"localtensor|globaltensor|regtensor|maskreg|tpipe|tque|tbuf|__ubuf__|__gm__|"
    r"setflag|waitflag|localmembar|pipebarrier|getblockidx|getblocknum|tiletype|"
    r"make_tile|tile_group|memoryspace|mutex|section_vector|\baddr\w*\b|pl\.range",
    re.I,
)
GENERALITY_SAFETY = re.compile(
    r"\b(?:dtype|shape|stride|mask|valid|align|ceil|chunk|tail|boundary|contiguous|"
    r"dynamic|element_size|unsupported|epsilon|eps\b|is_bf|is_f|type_traits|"
    r"static_assert|assert|raise\b|min\b|max\b)\b", re.I
)


def in_ranges(line_no: int, ranges: list[list[int]]) -> bool:
    return any(start <= line_no <= end for start, end in ranges)


def classify(line: str, line_no: int, host_ranges: list[list[int]], comment_state: str | None):
    stripped = line.strip()
    if comment_state:
        closed = stripped.count(comment_state) % 2 == 1
        return "structure_docs", None if closed else comment_state
    if stripped.startswith("/*"):
        return "structure_docs", None if "*/" in stripped else "*/"
    for delimiter in ('"""', "'''"):
        if stripped.startswith(delimiter):
            return "structure_docs", delimiter if stripped.count(delimiter) % 2 == 1 else None
    if in_ranges(line_no, host_ranges) and stripped and not COMMENT_OR_STRUCTURE.search(line):
        return "host_dispatch", False
    if COMMENT_OR_STRUCTURE.search(line):
        return "structure_docs", False
    # Priority reflects responsibility: explicit movement and hardware control are
    # more diagnostic of abstraction burden than incidental arithmetic in offsets.
    if DATA_MOVEMENT.search(line):
        return "data_movement", False
    if CORE_MATH.search(line):
        return "core_math", False
    if SCHEDULING_MEMORY.search(line) or SCHEDULING_MEMORY_EXTRA.search(line):
        return "scheduling_memory", False
    if GENERALITY_SAFETY.search(line):
        return "generality_safety", False
    return "structure_docs", False


def analyze_file(relative_path: str, host_ranges: list[list[int]]):
    path = REPO_ROOT / relative_path
    lines = path.read_text(encoding="utf-8").splitlines()
    counts = Counter()
    records = []
    comment_state = None
    for line_no, line in enumerate(lines, 1):
        category, comment_state = classify(line, line_no, host_ranges, comment_state)
        counts[category] += 1
        records.append({"line": line_no, "category": category})
    return counts, records, len(lines)


def main():
    output = {
        "method": {
            "unit": "physical source line",
            "exclusive": True,
            "description": "Host ranges are audited by file/line; device lines use explicit API/token rules with conservative structure fallback.",
            "categories": CATEGORIES,
            "limitations": "A line has one dominant responsibility; this is a maintainability view, not compiler IR or runtime instruction share.",
        },
        "implementations": [],
    }
    for implementation in IMPLEMENTATIONS:
        total_counts = Counter()
        files = []
        for relative_path in implementation["files"]:
            counts, records, total = analyze_file(
                relative_path, implementation["host_ranges"].get(relative_path, [])
            )
            total_counts.update(counts)
            files.append({
                "path": relative_path,
                "loc": total,
                "counts": dict(counts),
                "line_classification": records,
            })
        output["implementations"].append({
            "label": implementation["label"],
            "loc": sum(total_counts.values()),
            "counts": {key: total_counts[key] for key in CATEGORIES},
            "semantic_loc": sum(total_counts[key] for key in CATEGORIES if key != "structure_docs"),
            "files": files,
        })

    destination = REPORT_DIR / "code_composition.json"
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("generated", destination)


if __name__ == "__main__":
    main()
