# -*- coding: utf-8 -*-
r"""按函数统计 Ascend C 内核里的 op 类型与跨 pipe 往返次数。

目的：`T = F + ceil(m/B)*c` 里 `F` 与 `c` 在计时上不可辨识，但**源码里可辨识**。
     重点是"每查询的 S<->V 往返"（GetValue / SetValue / SetFlag / WaitFlag）
     与"每查询的 permute"（Gather / GatherMask / CompareScalar / DataCopy）。

用法：
    python -B build\census.py ops\radius\v940-c2vec\op_kernel\radius.cpp
    python -B build\census.py <file> --grep GridScan
"""
import io, re, sys, collections

OPS = [
    ("GetValue",      r"\bGetValue\s*<|\bGetValue\s*\(|\.GetValue\s*\("),
    ("SetValue",      r"\bSetValue\s*<|\bSetValue\s*\(|\.SetValue\s*\("),
    ("SetFlag",       r"\bSetFlag\s*<"),
    ("WaitFlag",      r"\bWaitFlag\s*<"),
    ("PipeBarrier",   r"\bPipeBarrier\s*<"),
    ("SyncAll",       r"\bSyncAll\s*\("),
    ("DataCopyPad",   r"\bDataCopyPad\s*\("),
    ("DataCopy",      r"(?<!Pad)\bDataCopy\s*\("),
    ("GatherMask",    r"\bGatherMask\s*\("),
    ("Gatherb",       r"\bGatherb\s*\("),
    ("Gather",        r"(?<![A-Za-z])Gather\s*[<(]"),
    ("CompareScalar", r"\bCompareScalar\s*\("),
    ("Compare",       r"(?<![A-Za-z])Compare\s*\("),
    ("Cast",          r"(?<![A-Za-z])Cast\s*\("),
    ("Duplicate",     r"\bDuplicate\s*[<(]"),
    ("Select",        r"(?<![A-Za-z])Select\s*[<(]"),
    ("Reduce",        r"\b(WholeReduceSum|ReduceSum|BlockReduceSum|WholeReduceMax)\s*[<(]"),
    ("AddsMulsSub",   r"\b(Adds|Muls|Sub|Add|Mul|Div|Max|Min|Exp|Sqrt|Abs|And|Or)\s*<"),
]

FUNC = re.compile(r"^\s*(?:template\s*<.*>\s*)?__aicore__\s+(?:inline\s+)?[\w:<>,\s\*&]+?\b(\w+)\s*\(")


def main():
    path = sys.argv[1]
    filt = None
    if "--grep" in sys.argv:
        filt = sys.argv[sys.argv.index("--grep") + 1]
    raw = io.open(path, "r", encoding="utf-8", newline="").read()
    lines = raw.split("\n")

    starts = []
    for i, ln in enumerate(lines):
        m = FUNC.match(ln)
        if m:
            starts.append((i, m.group(1)))
    starts.append((len(lines), "<EOF>"))

    rows = []
    for k in range(len(starts) - 1):
        a, name = starts[k]
        b = starts[k + 1][0]
        body = "\n".join(lines[a:b])
        if b - a < 3:
            continue
        if filt and filt.lower() not in name.lower():
            continue
        c = collections.OrderedDict()
        for label, pat in OPS:
            n = len(re.findall(pat, body))
            if n:
                c[label] = n
        rows.append((name, a + 1, b - a, c))

    hdr = ["func", "L", "lines"]
    labels = []
    for label, _ in OPS:
        if any(label in r[3] for r in rows):
            labels.append(label)
    hdr += labels
    w = max([len(r[0]) for r in rows] + [8])
    print("%-*s %6s %6s  %s" % (w, hdr[0], hdr[1], hdr[2], " ".join("%-13s" % x for x in labels)))
    for name, L, n, c in rows:
        cells = []
        for lab in labels:
            v = c.get(lab, 0)
            cells.append("%-13s" % (v if v else "."))
        print("%-*s %6d %6d  %s" % (w, name, L, n, " ".join(cells)))

    print("")
    print("== 只看跨 pipe 往返（每查询若未摊薄，就是每查询的硬价）==")
    tw = sum(r[3].get("GetValue", 0) + r[3].get("SetValue", 0) +
             r[3].get("SetFlag", 0) + r[3].get("WaitFlag", 0) for r in rows)
    print("   GetValue=%d SetValue=%d SetFlag=%d WaitFlag=%d 合计=%d" % (
        sum(r[3].get("GetValue", 0) for r in rows),
        sum(r[3].get("SetValue", 0) for r in rows),
        sum(r[3].get("SetFlag", 0) for r in rows),
        sum(r[3].get("WaitFlag", 0) for r in rows), tw))
    tp = sum(r[3].get("Gather", 0) + r[3].get("GatherMask", 0) +
             r[3].get("Gatherb", 0) + r[3].get("CompareScalar", 0) for r in rows)
    print("   Gather=%d GatherMask=%d CompareScalar=%d 合计=%d" % (
        sum(r[3].get("Gather", 0) for r in rows),
        sum(r[3].get("GatherMask", 0) for r in rows),
        sum(r[3].get("CompareScalar", 0) for r in rows), tp))


if __name__ == "__main__":
    main()
