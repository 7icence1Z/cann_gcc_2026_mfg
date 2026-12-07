import json
import os
import tempfile

import pytest
import torch

# test 函数名 -> (TC 编号, TC 描述)
TC_OF_TEST = {
    "test_shapes": ("TC-01", "基础 radius"),
    "test_general_shapes": ("TC-01", "基础 radius"),
    "test_known_case": ("TC-01", "基础 radius"),
    "test_bf16_shapes": ("TC-01", "基础 radius (bf16)"),
    "test_batch": ("TC-02", "batch"),
    "test_batch_ignore_same_index": ("TC-02", "batch + ignore_same_index"),
    "test_bf16_batch": ("TC-02", "batch (bf16)"),
    "test_max_neighbors": ("TC-03", "max_num_neighbors 截断"),
    "test_self_connections": ("TC-04", "ignore_same_index"),
    "test_radius_graph": ("TC-05", "radius_graph loop/flow"),
    "test_radius_graph_batch": ("TC-05", "radius_graph loop/flow"),
    "test_bf16_radius_graph": ("TC-05", "radius_graph (bf16)"),
    "test_float64": ("TC-06", "float64 L2 路径"),
    "test_bf16_float64": ("TC-06", "float64 L2 路径 (bf16)"),
    "test_empty_input": ("TC-07", "空输入"),
}

_REPORT_FILE = os.path.join(tempfile.gettempdir(), "radius_tc_report.jsonl")


@pytest.fixture(autouse=True)
def clear_npu_cache():
    yield
    if hasattr(torch, 'npu'):
        try:
            torch.npu.synchronize()
            torch.npu.empty_cache()
        except Exception:
            pass


def pytest_sessionstart(session):
    if os.path.exists(_REPORT_FILE):
        os.remove(_REPORT_FILE)


def pytest_runtest_makereport(item, call):
    if call.when == "call":
        base = getattr(item, "originalname", item.name) or item.name
        tc = TC_OF_TEST.get(base)
        rec = {
            "base": base,
            "case": item.name,
            "tc": tc[0] if tc else None,
            "desc": tc[1] if tc else None,
            "passed": call.excinfo is None,
        }
        with open(_REPORT_FILE, "a") as f:
            f.write(json.dumps(rec) + "\n")


def pytest_sessionfinish(session, exitstatus):
    records = []
    if os.path.exists(_REPORT_FILE):
        with open(_REPORT_FILE) as f:
            for line in f:
                try:
                    records.append(json.loads(line))
                except Exception:
                    pass
    if not records:
        return
    agg = {}
    for r in records:
        if not r["tc"]:
            continue
        entry = agg.setdefault(r["tc"], [True, r["desc"], []])
        entry[0] = entry[0] and r["passed"]
        entry[2].append((r["case"], r["passed"]))
    print("\n" + "=" * 76)
    print("radius 验收结果汇总（对齐任务书 §6 TC-01~07）")
    print("=" * 76)
    for tc in sorted(agg):
        ok, desc, cases = agg[tc]
        status = "PASS" if ok else "FAIL"
        allc = ", ".join(f"{c}" for c, _ in cases)
        print(f"  {tc} {desc:<24s} {status:<5s} ({len(cases)} 用例) {allc}")
    print("=" * 76)
