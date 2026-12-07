import pathlib, hashlib
p = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\ustax\REPORT.md")
s = p.read_text(encoding="utf-8")
old = """| `v2202` #1 | 6.890 | 1.34308 | 53.83 | 38.83 |
| `v2517` | 7.337 | 1.43021 | 50.06 | 36.80 |
| 差 | +0.447 µs | — | **−3.77 单格** | **−2.03** |"""
new = """| `v2202` #1 | 6.890 | 1.343080 | **57.888** | 38.83 |
| `v2517` | 7.337 | 1.430214 | **53.121** | 36.80 |
| 差 | +0.447 µs | — | **−4.767 单格** | **−0.596** |"""
assert old in s
s = s.replace(old, new)

old2 = "**本页不主张任何\"分数收益\"**：T1 的串行价 −0.082 µs 在 c1 上只值 **+0.65 单格 / +0.08 均分**，低于单发可读门槛。"
new2 = ("**本页不主张任何\"分数收益\"**：T1 的串行价会让 c1 从 7.487 降到约 7.405，单格 51.749 → 52.486 = "
        "**+0.738 单格 / +0.092 均分**（四步：1.443470 → ln/0.405465 = 0.905396 → +1 = 1.905396 → 100÷ = 52.486），"
        "**远低于「单发可读、预期 > +0.5 均分才发炮」的门槛** ⇒ 这条只登记、不主张。")
assert old2 in s
s = s.replace(old2, new2)
p.write_bytes(s.encode("utf-8"))

footer = """- 文件：`build\\ustax\\REPORT.md`
- **字节数**：{B} B
- **行数**：{L} 行（`\\n` 计数）
- **md5**：`{M}`
- `\\r\\n` 个数：**{CRLF}**（要求 0）
- 裸 `\\r` 个数：**{CR}**（要求 0）
- 控制字符（`< 0x20` 且非 `\\n`/`\\t`）：**{CTRL}**（要求 0；实测集合 {SET}）
- `\\ufffd` 个数：**{REPL}**（要求 0）
- 编码：UTF-8 无 BOM；换行 LF（本文件由 Python `write_bytes` 直写，不经 PowerShell 字符串）

### 7.1 本页引用的源文件实测（全部本地回读核对）

| 文件 | 字节 | 行 | md5 |
|---|---|---|---|
| `ops/radius/v2202-c5-cidfold/op_kernel/radius.cpp` | 322 442 | 5 860 | `9aa1f389486ca725695c75c85960a07e` |
| `ops/radius/v2323-v2202-best/op_kernel/radius.cpp` | 338 609 | 6 085 | `2dff59733beba102f561d204fe553cd0` |
| `ops/radius/v2335-us4-fma/op_kernel/radius.cpp` | 340 492 | 6 103 | `6c4387b2b496c7750af718932ce9b9d9` |
| `ops/radius/v2474-t4tab/op_kernel/radius.cpp` | 341 346 | 6 113 | `32694787deb8caa92c9d4a453742e316` |
| `ops/radius/v2499-c3off/op_kernel/radius.cpp` | **347 081** | 6 193 | `3fceb6db896b204e6728b03228a7bfc8` |
| `ops/radius/v2517-us4defma/op_kernel/radius.cpp` | 340 951 | 6 115 | `52242869be33604685028df6d4dfb178` |
| `ops/radius/v2522-entboot/op_kernel/radius.cpp` | 341 719 | 6 116 | `3becacfc06a799f9e94381fd8d3e4e2b` |
| 六包共同的 `op_host/radius.cpp` | 22 801 | — | `3a9117f4cbec71b55c9dc38203abcd38` |
| 六包共同的 `op_kernel/radius_tiling.h` | 1 562 | — | `1036a15004028cf2b3069319c56a7618` |
| 六包共同的 `op_kernel/tiling_key_radius.h` | 3 430 | — | `afada4ae46bf3485043760dd0bd40bde` |

> 任务书把 `v2499` 写成「318 473 B」——那是判题回执的**字符数**（见表头），本地字节数是 **347 081**。
> `v2517` 任务书写 6 114 行，实测 **6 115** 行。

### 7.2 本页新增的文件（全在 `build/ustax/`，无一处改动既有文件）

`REPORT.md`（本页）、`_hunks.py`（32 个 hunk + 函数归属，可复跑）、`_w1.py` / `_w2.py` / `_sc.py`（生成本页与算分，留档）。
差分原文另存：`diff_v2202__v2474.diff`（527 行）等 6 份。

---

**一句话交回给你**：`v2202 → v2474` 这条差分上**没有税源**——`RadiusSmallDirect` 里唯一生效的一行（FMA）是**减税**的，
唯一"真有税"的是 `v2323` 那次 +16.2 KB 合并的体积税（≤ 0.081 µs/格），而它退不动。
你预登记的那条反证（`回退后 c1 ≥ 7.0 ⇒ 停`）在 `v2517` 上 **已经点火（7.337）**，可以照纪律收工。
"""

B=len(p.read_bytes()); t=p.read_text(encoding="utf-8")
CRLF=p.read_bytes().count(b"\r\n"); CR=p.read_bytes().count(b"\r")
CTRL=sorted({hex(ord(c)) for c in t if ord(c)<0x20 and c not in "\n\t"})
REPL=t.count("\ufffd"); M=hashlib.md5(p.read_bytes()).hexdigest(); L=t.count("\n")
s = t + "\n" + footer.format(B=B, L=L, M=M, CRLF=CRLF, CR=CR, CTRL=len(CTRL), SET=(CTRL or "空集"), REPL=REPL)
p.write_bytes(s.encode("utf-8"))

b=p.read_bytes(); t=p.read_text(encoding="utf-8")
print(f"FINAL bytes={len(b)} lines={t.count(chr(10))} md5={hashlib.md5(b).hexdigest()}")
print("crlf=",b.count(b"\r\n"),"cr=",b.count(b"\r"),"ufffd=",t.count("\ufffd"),
      "ctrl=",[hex(ord(c)) for c in t if ord(c)<0x20 and c not in "\n\t"])
