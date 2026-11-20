"""AGENTS.md 补齐 v274 的结果（⑥ 只换了开头，结果还没写进去）+ 顶部炮数行。"""

import io

AG = "AGENTS.md"
text = io.open(AG, encoding="utf-8", newline="").read()
assert "\r\n" not in text

TAIL_OLD = "FP32 锁舍入降为\"最后一发清扫\"（文档自己也写不承诺过 TP2）。"
TAIL_NEW = ("FP32 锁舍入降为\"最后一发清扫\"（文档自己也写不承诺过 TP2）。"
            "**实测：用例 1 `Pass 47.444 µs`、用例 2 `0.325` ⇒ 占用一致仅 **65%%**、`Σ|n−g| = 0.35E`，"
            "命中「`p < 0.36`」支 ⇒ **停止调 `row1`**（本发天花板 `0.65`，与 `row1` 无关）；"
            "派生 `G = F − 0.35E ≤ 0.65E` ⇒ golden 本发最多填 65%%。**下一发 = 写全 `-1` 探针**（`p = 1 − G/E`，零前提量 `G`）。")

COUNT_OLD = ("**04 Radius 已连跑 88 炮（`build/shotlog.tsv` 88/88 三要素齐全，`python tools/shots_verify.py` exit 0；"
             "11-18 当日 46 炮）")
COUNT_NEW = ("**04 Radius 已连跑 89 炮（`build/shotlog.tsv` 89/89 三要素齐全，`python tools/shots_verify.py` exit 0；"
             "11-18 当日 47 炮）")

for old, new in [(TAIL_OLD, TAIL_NEW), (COUNT_OLD, COUNT_NEW)]:
    assert text.count(old) == 1, (text.count(old), old[:60])
    text = text.replace(old, new)

ctrl = [c for c in text if ord(c) < 0x20 and c not in "\n\t"]
assert not ctrl, ctrl
io.open(AG, "w", encoding="utf-8", newline="\n").write(text)
raw = io.open(AG, "rb").read()
print("bytes", len(raw), "CRLF", raw.count(b"\r\n"),
      "headroom 65536:", 65536 - len(raw), " 65141:", 65141 - len(raw))
print("tail", repr(text[-30:]))
print("has 0.325:", "0.325" in text, "| has 第 47 炮:", "第 47 炮" in text)
