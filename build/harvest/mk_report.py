# -*- coding: utf-8 -*-
"""Build build/harvest/REPORT.md = header + ops/radius/v2561-harvest/NOTES.md + appendices.

只读 NOTES.md，写 build/harvest/REPORT.md（LF-only）。不碰任何已被冻结的文件。
"""
import hashlib
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
NOTES = ROOT / "ops" / "radius" / "v2561-harvest" / "NOTES.md"
OUT = ROOT / "build" / "harvest" / "REPORT.md"

nb = NOTES.read_bytes()
nt = nb.decode("utf-8")

HEADER = """# v2561-harvest · 回收审计报告（REPORT）

> **本文件 = 交付包的 `NOTES.md` 全文（§1–§8，逐字）＋ 附录 A–E。**
> 包：`ops/radius/v2561-harvest`。结论：**0 条机制可搬，本包为空包（四个源文件与基线 `v2552-us4all` 逐字节相同），建议不发炮。**
> 生成方式：`python build/harvest/mk_report.py`（只读 NOTES.md，不改任何源文件）。
> NOTES.md 本体：{} B / md5 `{}` / 行数 {}。

---

""".format(len(nb), hashlib.md5(nb).hexdigest(), nt.count("\n") + (0 if nt.endswith("\n") else 1))

APPENDIX = """
---

# 附录 A · 复现命令（本机，串行，无并发）

```
# 门①  语义 34 用例
python -X utf8 -B build/v2202_suite/run_suite.py v2561-harvest
# 门②  判题拓扑 102 用例（每核 ok=B/B + Σnq==m）
python -X utf8 -B build/uslean2/harness_uslean32.py v2561-harvest --bns=40
# 门③  排序链 / 薄路 25 用例
python -X utf8 -B build/us4verify/run_us4verify.py v2561-harvest
```

本报告 §4 的三份读数就是上面三条命令在**最终字节**（kernel md5 `e39bace169823f9a09a3918fc3637869`）上的输出。

---

# 附录 B · 产物清单

| 路径 | 用途 |
|---|---|
| `ops/radius/v2561-harvest/` | 交付包（4 源文件 + 本报告的 §1–§8 原文 `NOTES.md`） |
| `build/harvest/REPORT.md` | 本文件 |
| `build/harvest/mk_report.py` | 本文件的生成脚本（只读 NOTES.md，LF-only） |
| `build/harvest/v2474.diff` | `git diff --no-index` 原文（60 002 B，UTF-16LE，PowerShell 重定向产物） |
| `build/harvest/v2474_minus.txt` | 基线独有 321 行（= v2474 之后新合入的东西） |
| `build/harvest/v2474_plus.txt` | v2474 独有 79 行（= 旧 FMA + 旧入口 12 次标量读） |
| `build/harvest/_mut_backup.cpp` | §5 阴性对照的逐字节备份（361 165 B，md5 `e39bac…7869`）；恢复后已删除 |

**没有写过的**：任何既存 `ops/radius/v*` 包、`build/` 里任何既有文件、`data/`、`tools/`、`docs/`、`refs/`。
**没有做过的**：`fire_pkg.py`、`cannjudge.py submit`、任何 `git add/commit/push/merge/rebase/checkout/reset/stash`。

---

# 附录 C · 候选 diff 统计（`git diff --no-index --numstat`）

| 对比 | 文件 | +/- | 说明 |
|---|---|---|---|
| `v2474-t4tab` → `v2552-us4all` | `op_kernel/radius.cpp` | 基线独有 321 行 / v2474 独有 79 行 | 唯一的 v2474 机制（Tile4 建表坡道）两边都有；v2474 独有的是**已回滚**的 FMA 与旧入口读 |
| `v2335-us4-fma` → 其祖 | `op_kernel/radius.cpp` | 2 hunk / 净 +14 注释 +2 代码 −9 | 全部是 `MulAddDst`；基线 L2675 已按 6/6 读数回滚 |
| `v900-nbw` → `v870` | `op_kernel/radius.cpp` | +804 B（两处） | 机制 B 删 `oIX`，在基线里 `oIX` 已被 `pmsk` 占用 |
| `v930-bulk` → `v870` | `op_kernel/radius.cpp` | +2 720 B（≈110 行） | 八分格子表；`used>2048` fail-closed + 与 `ExactFast` 同区域 |
| `v970-tplkt` → `v870` | `tiling_key_radius.h` | +59 B | 门禁对该文件零校验力；真机已判负 |

`v2523-c4dbl` / `v2541-c1forge` **不在表内**：它们是基线自己的父包 / 祖先，diff 为空（逐字节继承）。

---

# 附录 D · 时间线（2026-12-05）

| 时刻 | 动作 |
|---|---|
| 15:26:48 | 接派工；确认包目录不存在 |
| 15:27–15:32 | 整目录复制基线 → `v2561-harvest`；四文件 md5 与基线逐一核对 |
| 15:32–15:34 | 逐候选做 `git diff --no-index` + 逐 hunk 分类（v2474 / v2335 / v900 / v930 / v970） |
| 15:35 | 门① 34/34 PASS；门② 102/102 PASS；门③ 25/25 PASS |
| 15:36:51 | §5 阴性对照：备份 → 改一个字符 → 门①仍 PASS（零覆盖）/ 门② FAIL |
| 15:37 | 整字节恢复；md5 回到 `e39bac…7869` |
| 15:38–15:40 | 三门在最终字节上重跑，全 PASS（§4 的三份读数） |
| 15:41–15:50 | 逐格四步算分、窗口复核、写 `NOTES.md` 与本报告 |

---

# 附录 E · 本次**没有**做的事（不假装做过）

1. **没有发炮**，也没有任何新的判题机读数；§6 的"当前 µs"全部来自 `v2552-us4all` 的 2026-12-05 13:42:33 那一发（派工给定）。
2. **没有实测任何性能**：三门只证语义 / 拓扑 / 排序链，不证速度。
3. **没有评估**隐藏 shape 上的行为：本包代码与基线逐字节相同，隐藏 shape 的行为也必然相同。
4. **没有为了让包"看起来有货"而硬搬 `v930-bulk`**：它的 fail-closed 正好关在 c5（`al≈2176>2048`），
   而 +1.0 全部来自 c5；硬搬只会给 c4 留下 ≈+0.2 的 `[UNVERIFIED]` 风险，低于发炮门（派工原文：
   "宁可交一个只搬了 2 条机制、但每条都有变异证明的包"；本包是它的下界：**0 条机制、0 条假证明**）。
5. **没有修改基线**：`ops/radius/v2552-us4all` 及其它任何包的 md5 未变。
"""

body = HEADER + nt + ("" if nt.endswith("\n") else "\n") + APPENDIX
OUT.write_bytes(body.encode("utf-8"))

b = OUT.read_bytes()
t = b.decode("utf-8")
print("wrote", OUT)
print("bytes", len(b), "lines", t.count("\n"))
print("md5", hashlib.md5(b).hexdigest())
print("CRLF", b.count(b"\r\n"), "bareCR", b.count(b"\r") - b.count(b"\r\n"))
print("BOM", b[:3] == b"\xef\xbb\xbf", "U+FFFD", t.count("\ufffd"))
print("ctrl", [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"])
