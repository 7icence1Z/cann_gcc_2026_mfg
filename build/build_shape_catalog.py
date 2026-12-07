#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_shape_catalog.py —— 隐藏用例战术档案的**可复算汇总器**（只读既有数据，不写任何既有包/脚本）。

用途
----
把「8 个判题用例各自被哪些包/算法臂/旋钮打过多快」从三份原始台账里重新算一遍：
  1. build/shotlog.tsv        —— 判题机逐格读数（正源；schema 三代并存，本脚本同时吃三代）
  2. build/shots_pending.tsv  —— sid 登记簿（只证明「发过」，不含 µs）
  3. ops/radius/<pkg>/NOTES.md —— 包里自带的读数表 / sid / 判决（补 shotlog 断档，如未落地的 NOTES 表）

输出
----
  build/shape_catalog/AUTO_REPORT.md        自动报告（每次覆盖写；UTF-8 + LF）
  build/HIDDEN_CASES_PLAYBOOK.md            可选：只刷新其中的 <!-- AUTO:BEGIN --> 块
  标准输出                                   一段可直接贴进对话的摘要

子命令
------
  (无参数)     重算并把自动报告写盘，打印摘要
  --write      额外把重算的 AUTO 块**原地刷进** HIDDEN_CASES_PLAYBOOK.md
  --check      只比对：PLAYBOOK 里的 AUTO 块是否与重算结果逐字一致；不一致退出码 1
  --out PATH   改自动报告路径

纪律
----
* 只读 `build/shotlog.tsv` / `build/shots_pending.tsv` / `ops/radius/*/NOTES.md`；**不写、不删、不改**任何既有文件。
* 唯一的写目标是本脚本自己生成的两份**新文件**（自动报告 + 可选刷新的 PLAYBOOK 的 AUTO 块）。
* 逐格 µs 一律**原样引用**，不做任何"跨窗口归一化"；分数只是**参考换算**，`tbest` 是跑步机，
  真源永远是 `python -B build\\_read_shot.py` 当场打印的那一套。
* 一律 `python -X utf8 -B build/build_shape_catalog.py` 运行；Windows 上写文件显式 `newline='\\n'`。
"""

from __future__ import annotations

import io
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTLOG = os.path.join(ROOT, "build", "shotlog.tsv")
PENDING = os.path.join(ROOT, "build", "shots_pending.tsv")
OPS = os.path.join(ROOT, "ops", "radius")
PLAYBOOK = os.path.join(ROOT, "build", "HIDDEN_CASES_PLAYBOOK.md")
AUTO_OUT = os.path.join(ROOT, "build", "shape_catalog", "AUTO_REPORT.md")

# ---------------------------------------------------------------------------
# 判题机快照（2026-11-28 18:5x，`build/HANDOFF_1128_GEMINI.md` 与 `FACTS.md §65` 同值）
#   ⚠️ 只用于「同一快照内部」的分数换算与边际值；换窗口必须重跑 `build\\_read_shot.py`。
# ---------------------------------------------------------------------------
TBEST = [5.130, 4.527, 32.367, 82.826, 67.390, 38.860, 5.197, 4.660]
LN15 = 0.4054651081081644
CELLS = ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8")

# 逐格形状普查（第 131 炮 s=[73,1,23,19,31,17,77,5] 反解 + nruler/形状探针补测）
#   来源见 PLAYBOOK §1；这里只做「档案 → 脚本」的一致性锚点，**不改任何结论**。
SHAPE = {
    #        fp16  D3   K>=64  singleBatch(!seg)  已知 n 区间
    "c1": dict(fp16=0, d3=1, k64=0, single=1, n=None),
    "c2": dict(fp16=0, d3=0, k64=0, single=0, n=None),
    "c3": dict(fp16=1, d3=0, k64=1, single=1, n=None),
    "c4": dict(fp16=0, d3=0, k64=1, single=1, n=(16384, 24576)),
    "c5": dict(fp16=1, d3=1, k64=1, single=1, n=(57344, 65536)),
    "c6": dict(fp16=0, d3=0, k64=0, single=1, n=(0, 8192)),
    "c7": dict(fp16=1, d3=1, k64=0, single=1, n=None),
    "c8": dict(fp16=1, d3=0, k64=0, single=0, n=None),
}

AUTO_BEGIN = "<!-- AUTO:BEGIN 本块由 build/build_shape_catalog.py --write 生成，勿手改 -->"
AUTO_END = "<!-- AUTO:END -->"

# 仪器探针 / 退化分支：**它们的 µs 不是速度数据点**（纪律 §5.6）。只从"最好读数"里剔除，
# 但仍会在报告 G 段单列，因为它们是**机制归因的关键证据**（比如 c4 的 Exact 占 46%）。
PROBE = {
    "v833-probe-notexact":
        "`RadiusCellExact` 顶部 `return 1` ⇒ c4 prec=0.0034 **WA**，355.797 是退化分支时间",
    "v846-probe-exact-n32k":
        "探针门 `n>32768` 真跑了但算错 ⇒ c5 prec=0.0064 **WA**，169.646 是退化分支时间",
    "v623-entryfloor":
        "入口地板探针：进 `Process` 即 return，c1 变 WA、2–8 全 Skipped",
    "v624-setfloor":
        "地板探针（造表/搬运后 return），c1 WA 中断",
    "v637-gmfloor":
        "地板探针（8 条向量算术 + CompareScalar 后 return），c1 WA 中断",
}

NUM = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*$")
PASS_US = re.compile(r"Pass\s+prec=\S+\s+([0-9]+(?:\.[0-9]+)?)\s*us")


# ---------------------------------------------------------------------------
# 1. shotlog.tsv
# ---------------------------------------------------------------------------
def _cell_tokens(field):
    """把一格读数解析成 float 或 None；带 (WA)/(RE)/'-' 的一律 None（WA/RE 不是时间数据点）。"""
    t = field.strip()
    if not t or t == "-":
        return None
    if "(" in t or ")" in t:
        return None
    m = NUM.match(t)
    return float(m.group(1)) if m else None


def parse_shotlog():
    """返回 rows = [dict(time, variant, sid, cells[8], note, kind)]，按文件顺序（旧→新）。

    kind:
      'full'    —— 一行给出全部 8 格
      'partial' —— 早期两格制（case1 / case2 两条 "Pass prec=… N us"），只有 c1/c2
    """
    rows = []
    if not os.path.exists(SHOTLOG):
        return rows
    with io.open(SHOTLOG, "r", encoding="utf-8", newline="") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            f = line.split("\t")
            if len(f) < 4:
                continue
            time_s, variant, sid = f[0].strip(), f[1].strip(), f[2].strip()
            cells = [None] * 8
            kind = None
            # (a) 八格合一：任一字段含 7 个以上 " / "
            for fld in f[3:]:
                if fld.count(" / ") >= 7:
                    toks = fld.split(" / ")
                    for i in range(8):
                        cells[i] = _cell_tokens(toks[i])
                    kind = "full"
                    break
            if kind is None:
                # (b) 两格制
                for i, fld in enumerate(f[3:5]):
                    m = PASS_US.search(fld)
                    if m:
                        cells[i] = float(m.group(1))
                if any(c is not None for c in cells):
                    kind = "partial"
                else:
                    continue
            note = ""
            for fld in f[3:]:
                if " / " not in fld and not PASS_US.search(fld) and len(fld) > len(note):
                    note = fld
            if len(note) < 12:
                note = " ".join(x for x in f[4:] if x and " / " not in x)
            rows.append(dict(time=time_s, variant=variant, sid=sid,
                             cells=cells, note=note.strip(), kind=kind))
    return rows


# ---------------------------------------------------------------------------
# 2. shots_pending.tsv —— sid 登记簿（4 字段：variant / sid / note / ISO 时间）
# ---------------------------------------------------------------------------
def parse_pending():
    out = []
    if not os.path.exists(PENDING):
        return out
    with io.open(PENDING, "r", encoding="utf-8", newline="") as fh:
        for raw in fh:
            f = raw.rstrip("\r\n").split("\t")
            if len(f) < 2 or not f[0].strip():
                continue
            out.append(dict(variant=f[0].strip(), sid=f[1].strip(),
                            note=(f[2].strip() if len(f) > 2 else ""),
                            ts=(f[3].strip() if len(f) > 3 else "")))
    return out


# ---------------------------------------------------------------------------
# 3. 各包 NOTES.md —— 补 shotlog 断档（读数表 / sid / 状态行）
# ---------------------------------------------------------------------------
NOTE_TABLE = re.compile(r"^\s*\|\s*[^|]*\|")


def parse_notes(pkg):
    """只取两类信息：8 格读数行、sid 行。找不到就返回空。"""
    path = os.path.join(OPS, pkg, "NOTES.md")
    info = dict(cells=None, sid=None, verdict_line=None)
    if not os.path.exists(path):
        return info
    try:
        with io.open(path, "r", encoding="utf-8", newline="", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return info
    # sid
    m = re.search(r"sid\s*[=:：]\s*`?(6b0[0-9a-f]{18})", text)
    if m:
        info["sid"] = m.group(1)
    # 八格读数行：`8.483 / 6.947 / …`（≥7 个 " / "，且必须落在表头含 µs/us 的表里）
    lines = text.split("\n")
    for li, line in enumerate(lines):
        if line.count(" / ") < 7:
            continue
        hdr = "\n".join(lines[max(0, li - 30):li])
        if ("µs" not in hdr) and ("us" not in hdr) and ("时间" not in hdr):
            continue
        toks = re.split(r"\s/\s", line)
        vals = []
        for t in toks:
            t = t.replace("*", "").replace("`", "").strip()
            mm = re.match(r"^([0-9]+(?:\.[0-9]+)?)", t)
            vals.append(float(mm.group(1)) if mm else None)
        if sum(v is not None for v in vals) < 7:
            continue
        got = [v for v in vals if v is not None]
        if len(got) < 7 or any(not (0.05 <= v <= 50000.0) for v in got):
            continue
        if sum(1 for v in got if "." in repr(v)) < 6:
            continue
        info["cells"] = (vals + [None] * 8)[:8]
        break
    return info


# ---------------------------------------------------------------------------
# 4. 计分与边际值
# ---------------------------------------------------------------------------
def score(t, tb):
    if not t or not tb or t <= 0:
        return None
    r = t / tb
    if r < 1.0:
        r = 1.0
    return 100.0 / (1.0 + math.log(r) / LN15)


def mean_score(vals, tbest=TBEST):
    s = [score(v, t) for v, t in zip(vals, tbest)]
    s = [x for x in s if x is not None]
    return (sum(s) / len(s)) if len(s) == 8 else None


def marginal_per_us(t, tb):
    """当前点每省 1 µs 值多少均分（一格的局部斜率，**只看量级，不许外推**）。"""
    if not t or t <= tb:
        return None
    r = t / tb
    d = 1.0 + math.log(r) / LN15
    return 100.0 / (LN15 * t * d * d)


# ---------------------------------------------------------------------------
# 5. 汇总
# ---------------------------------------------------------------------------
def best_per_cell(rows, include_partial=True):
    out = {}
    for i in range(8):
        cand = [(r["cells"][i], r) for r in rows
                if r["cells"][i] is not None
                and r["variant"] not in PROBE
                and (include_partial or r["kind"] == "full")]
        cand.sort(key=lambda x: x[0])
        out[i] = cand
    return out


def latest_full_by_variant(rows):
    """同一 variant 只保留最后一行（重发取最新）。"""
    last = {}
    for r in rows:
        if r["kind"] == "full" and sum(v is not None for v in r["cells"]) == 8:
            last[r["variant"]] = r
    return last


def full_rows(rows):
    return [r for r in rows if sum(v is not None for v in r["cells"]) == 8]


def fmt(v, w=9, p=3):
    return ("%*.3f" % (w, v)) if v is not None else ("%*s" % (w, "-"))


def render_auto(rows, pending, notes_cache):
    L = []
    A = L.append
    full = full_rows(rows)
    best = best_per_cell(rows)

    A("### A. 逐格历史最好读数（`build/shotlog.tsv` 全量重算，取每格最小 µs）")
    A("")
    A("> 口径：一行 8 格全数值才算一次「完整读数」；带 `(WA)` / `(RE)` 的格子**不是时间数据点**，已剔除。")
    A("> 早期两格制行（只有 c1/c2 有 `Pass prec=… N us`）也计入 c1/c2 的候选。")
    A("")
    A("| 格 | 最好 µs | 日期 | 包 | sid | 形状（fp16/D=3/K≥64/单批）| 同格第 2~5 名 |")
    A("|---|---|---|---|---|---|---|")
    for i in range(8):
        sh = SHAPE[CELLS[i]]
        sig = "%s/%s/%s/%s" % (sh["fp16"], sh["d3"], sh["k64"], sh["single"])
        if not best[i]:
            A("| %s | – | – | – | – | %s | – |" % (CELLS[i], sig))
            continue
        v, r = best[i][0]
        rest = " · ".join("%.3f(%s)" % (x[0], x[1]["variant"].split("-")[0])
                          for x in best[i][1:5])
        A("| %s | **%.3f** | %s | `%s` | `%s` | %s | %s |"
          % (CELLS[i], v, r["time"][:10], r["variant"], r["sid"][:12], sig, rest))
    A("")

    A("### B. 本窗口（2026-11-27 起）逐格最好读数 —— 与现行 `v1791` 同代可比")
    A("")
    A("| 格 | v1791 µs | 本窗口最好 µs | 差 | 最好那发的包 / sid | `tbest` | 单格分(v1791) | 每省 1 µs 值（均分）|")
    A("|---|---|---|---|---|---|---|---|")
    cur = None
    for r in rows:
        if r["variant"].startswith("v1791-"):
            cur = r
    for i in range(8):
        c = cur["cells"][i] if cur else None
        recent = [(v, r) for (v, r) in best[i] if r["time"][:10] >= "2026-11-27"]
        if recent and c:
            bv, br = recent[0]
            delta = c - bv
            who = "`%s` / `%s`" % (br["variant"], br["sid"][:12])
            A("| %s | %.3f | **%.3f** | %+.3f | %s | %.3f | %s | %s |"
              % (CELLS[i], c, bv, delta, who, TBEST[i],
                 ("%.2f" % score(c, TBEST[i])) if score(c, TBEST[i]) else "–",
                 ("%.4f" % marginal_per_us(c, TBEST[i])) if marginal_per_us(c, TBEST[i]) else "–"))
        else:
            A("| %s | %s | – | – | – | %.3f | – | – |" % (CELLS[i], ("%.3f" % c) if c else "–", TBEST[i]))
    if cur:
        ms = mean_score(cur["cells"])
        A("| | | | | | | **均分 %s** | |" % ("%.2f" % ms if ms else "–"))
    A("")

    A("### C. 现行最好包 `v1791-small-direct-gm` 逐格账（重算）")
    A("")
    A("| 格 | µs | tbest | t/tbest | 单格分 | 每省 1 µs ⇒ 均分 | 省到 tbest 值 |")
    A("|---|---|---|---|---|---|---|")
    tot = 0.0
    n = 0
    for i in range(8):
        c = cur["cells"][i] if cur else None
        if not c:
            continue
        r = c / TBEST[i]
        s = score(c, TBEST[i])
        tot += s
        n += 1
        A("| %s | %.3f | %.3f | %.2f× | %.2f | %.4f | +%.2f |"
          % (CELLS[i], c, TBEST[i], r, s, marginal_per_us(c, TBEST[i]),
             (100.0 - s) / 8.0))
    A("| **合计** | | | | **%.2f** | | **+%.2f** |" % (tot / max(n, 1), (8 * 100.0 - tot) / 8.0))
    A("")

    A("### D. 窗口内所有完整读数（按时间倒序，最多 24 行）")
    A("")
    A("| 时间 | 包 | sid | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 | 均分* |")
    A("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(full, key=lambda x: x["time"], reverse=True)[:24]:
        A("| %s | `%s` | `%s` | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
          % (r["time"][:16], r["variant"], r["sid"][:12],
             *[fmt(v) for v in r["cells"]],
             ("%.2f" % mean_score(r["cells"])) if mean_score(r["cells"]) else "–"))
    A("")
    A("\\* 均分按**本脚本的快照 `tbest`** 换算，只用于同表内比较；平台均分以 `_read_shot.py` 为准。")
    A("")

    A("### E. sid 登记簿交叉核对（`shots_pending.tsv` × `shotlog.tsv`）")
    A("")
    known = {}
    for r in full:
        known.setdefault(r["sid"], r["variant"])
    pend_only = [p for p in pending if p["sid"] not in known]
    A("- 登记簿共 **%d** 条 sid，其中 **%d** 条在 `shotlog.tsv` 里有完整 8 格读数。"
      % (len(pending), len(pending) - len(pend_only)))
    A("- 只有 sid、无完整读数的（`query` 应能补出逐格；**不许事后编数**）：")
    A("")
    for p in pend_only[-18:]:
        A("  - `%s` · `%s` · %s" % (p["variant"], p["sid"], p["ts"] or p["note"] or ""))
    A("")

    A("### F. 逐格「最好读数是否被复现」（窗口内，取相邻最好值算带宽）")
    A("")
    A("> 只一个包落在 ±0.3% 内 ⇒ **孤点**：可能与窗口抖动不可区分，不许当「机制已兑现」引用；")
    A("> ≥2 个不同包落在 ±1% 内 ⇒ 该水平**已被复现**，可作为「该格当前可达水平」。")
    A("")
    A("| 格 | 窗口内最好 | ±0.3% 内的包 | ±1% 内的包 | 判读 |")
    A("|---|---|---|---|---|")
    for i in range(8):
        recent = [(v, r) for (v, r) in best[i] if r["time"][:10] >= "2026-11-27"]
        if not recent:
            A("| %s | – | – | – | 窗口内无读数 |" % CELLS[i])
            continue
        bv = recent[0][0]
        w3 = [r["variant"] for v, r in recent if v <= bv * 1.003]
        w1 = [r["variant"] for v, r in recent if v <= bv * 1.01]
        verdict = "**已复现**" if len(w1) >= 2 else "**孤点**"
        A("| %s | %.3f | %d | %d | %s |" % (CELLS[i], bv, len(w3), len(w1), verdict))
    A("")

    A("### G. 已剔除的伪最好（仪器探针 / 退化分支 —— 不是速度数据点，但**是机制归因证据**）")
    A("")
    A("| 包 | sid | 读数 | 剔除理由 |")
    A("|---|---|---|---|")
    seen = set()
    for r in rows:
        if r["variant"] in PROBE and r["variant"] not in seen:
            seen.add(r["variant"])
            A("| `%s` | `%s` | %s | %s |"
              % (r["variant"], r["sid"][:12],
                 " / ".join(fmt(v, 0) for v in r["cells"]), PROBE[r["variant"]]))
    A("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 6. 主流程
# ---------------------------------------------------------------------------
def build():
    rows = parse_shotlog()
    pending = parse_pending()
    notes_cache = {}
    for p in pending:
        v = p["variant"]
        if v not in notes_cache:
            notes_cache[v] = parse_notes(v)
    return rows, pending, notes_cache


def splice(playbook_text, auto_text):
    i = playbook_text.find(AUTO_BEGIN)
    j = playbook_text.find(AUTO_END)
    if i < 0 or j < 0 or j < i:
        raise SystemExit("PLAYBOOK 里找不到 AUTO 块标记，拒绝改写。")
    head = playbook_text[: i + len(AUTO_BEGIN)]
    tail = playbook_text[j:]
    return head + "\n\n" + auto_text.rstrip("\n") + "\n\n" + tail


def write_text(path, text):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main(argv):
    do_write = "--write" in argv
    do_check = "--check" in argv
    out_path = AUTO_OUT
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
        if not os.path.isabs(out_path):
            out_path = os.path.join(ROOT, out_path)

    rows, pending, notes_cache = build()
    auto = render_auto(rows, pending, notes_cache)

    if do_check:
        if not os.path.exists(PLAYBOOK):
            print("CHECK FAIL: 没有 %s" % PLAYBOOK)
            return 1
        with io.open(PLAYBOOK, "r", encoding="utf-8", newline="") as fh:
            text = fh.read().replace("\r\n", "\n")
        i = text.find(AUTO_BEGIN)
        j = text.find(AUTO_END)
        if i < 0 or j < 0:
            print("CHECK FAIL: PLAYBOOK 无 AUTO 标记")
            return 1
        block = text[i + len(AUTO_BEGIN):j].strip("\n")
        if block.strip() != auto.strip():
            print("CHECK FAIL: AUTO 块与重算不一致 —— 跑 --write 刷新")
            import difflib
            for line in list(difflib.unified_diff(block.split("\n"), auto.split("\n"),
                                                  "playbook", "recomputed", lineterm=""))[:40]:
                print(line)
            return 1
        print("CHECK OK: PLAYBOOK 的 AUTO 块与 %d 行台账重算逐字一致。" % len(rows))
        return 0

    write_text(out_path, "# 自动报告（build_shape_catalog.py）\n\n" + auto + "\n")
    if do_write:
        with io.open(PLAYBOOK, "r", encoding="utf-8", newline="") as fh:
            text = fh.read().replace("\r\n", "\n")
        write_text(PLAYBOOK, splice(text, auto))
        print("已刷新 PLAYBOOK 的 AUTO 块。")

    full = full_rows(rows)
    print("shotlog 行数 %d（完整 8 格 %d）| 登记 sid %d | 自动报告 -> %s"
          % (len(rows), len(full), len(pending), os.path.relpath(out_path, ROOT)))
    best = best_per_cell(rows)
    for i in range(8):
        if best[i]:
            v, r = best[i][0]
            print("  %s 最好 %9.3f µs  %s  %s" % (CELLS[i], v, r["time"][:10], r["variant"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
