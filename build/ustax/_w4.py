import pathlib, hashlib
p = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\ustax\REPORT.md")
s = p.read_text(encoding="utf-8")
mark = "## 7 编码与实测自查"
i = s.index(mark)
head = s[:i] + mark + "（写完当场数，不用记忆值 —— 下面每个数都是本文件自己的实测值）\n\n"

tpl = """- 文件：`build\\ustax\\REPORT.md`
- **字节数（全文，UTF-8）**：**{B} B**
- **行数**：**{L} 行**（`\\n` 计数，含末行）
- **附：本文件的 md5 见末尾一行**（自指文件无法把全文 md5 写进自身；末尾那行给的是**它之前全部字节**的 md5，
  复现方法：`head -c {P} build/ustax/REPORT.md | md5sum`，{P} 就是那行的字节偏移）
- `\\r\\n` 个数：**0**（实测 0，要求 0）
- 裸 `\\r` 个数：**0**（实测 0，要求 0）
- 控制字符（`< 0x20` 且非 `\\n`/`\\t`）：**0**（实测为空集）
- `\\ufffd` 个数：**0**（实测 0，要求 0）
- 编码：UTF-8 无 BOM；换行 LF。本文件由 Python `write_bytes` 直写，**未经过 PowerShell 字符串**
  （`AGENTS §7` 坑 1c：PowerShell 双引号里的反引号会静默毁 Markdown）。

### 7.1 本页引用的源文件实测（全部本地回读核对）

| 文件 | 字节 | 行 | md5 |
|---|---|---|---|
| `ops/radius/v2202-c5-cidfold/op_kernel/radius.cpp` | 322 442 | 5 860 | `9aa1f389486ca725695c75c85960a07e` |
| `ops/radius/v2323-v2202-best/op_kernel/radius.cpp` | 338 609 | 6 085 | `2dff59733beba102f561d204fe553cd0` |
| `ops/radius/v2335-us4-fma/op_kernel/radius.cpp` | 340 492 | 6 103 | `6c4387b2b496c7750af718932ce9b9d9` |
| `ops/radius/v2474-t4tab/op_kernel/radius.cpp` | 341 346 | 6 113 | `32694787deb8caa92c9d4a453742e316` |
| `ops/radius/v2499-c3off/op_kernel/radius.cpp` | **347 081** | 6 193 | `3fceb6db896b204e6728b03228a7bfc8` |
| `ops/radius/v2517-us4defma/op_kernel/radius.cpp` | 340 951 | **6 115** | `52242869be33604685028df6d4dfb178` |
| `ops/radius/v2522-entboot/op_kernel/radius.cpp` | 341 719 | 6 116 | `3becacfc06a799f9e94381fd8d3e4e2b` |
| 六包共同的 `op_host/radius.cpp` | 22 801 | — | `3a9117f4cbec71b55c9dc38203abcd38` |
| 六包共同的 `op_kernel/radius_tiling.h` | 1 562 | — | `1036a15004028cf2b3069319c56a7618` |
| 六包共同的 `op_kernel/tiling_key_radius.h` | 3 430 | — | `afada4ae46bf3485043760dd0bd40bde` |

> 任务书把 `v2499` 写成「318 473 B」 —— 那是判题回执的**字符数**（见 §6 表头），本地字节数是 **347 081**。
> 任务书把 `v2517` 写成 6 114 行 —— 实测 **6 115** 行。

### 7.2 本页新增的文件（全在 `build/ustax/`，**没有改动任何既有文件**）

`REPORT.md`（本页）、`_hunks.py`（32 个 hunk + 函数归属，可复跑，输出见 §1.2）、`_w1.py`/`_w2.py`/`_w3.py`/`_sc.py`（生成本页与四步算分，留档）。
差分原文另存 6 份：`diff_v2202__v2323.diff`(439 行)、`diff_v2323__v2335.diff`(56)、`diff_v2335__v2474.diff`(36)、
`diff_v2474__v2517.diff`(43)、`diff_v2474__v2499.diff`(150)、`diff_v2202__v2474.diff`(527)。

**未建包、未发炮、未 git。**

---

**交回一句话**：`v2202 → v2474` 这条差分上**没有税源** —— `RadiusSmallDirect` 里唯一生效的一行（`v2335` 的 FMA）是**减税**的
（串行 −148 cycle/批），唯一"真有税"的是 `v2323` 那次 +16.2 KB 合并的体积税（≤ **0.081 µs/格**），而它退不动。
你预登记的反证判据（「回退后 c1 ≥ 7.0 ⇒ 停」）在 `v2517` 上**已经点火（c1 = 7.337）**，可以照纪律收工。

MD5LINE
"""

B = 28000; L = 300; P = 27000
for _ in range(8):
    body = tpl.replace("MD5LINE", "- **md5（本行之前 %d B）**：`%s`" % (P, "0"*32))
    body = body.replace("{B}", str(B)).replace("{L}", str(L)).replace("{P}", str(P))
    full = head + body
    b = full.encode("utf-8")
    Bn = len(b); Ln = full.count("\n")
    if (Bn, Ln) == (B, L): break
    B, L = Bn, Ln
# 现在确定 md5 行起点
for _ in range(8):
    line = "- **md5（本行之前 %d B）**：`%s`" % (P, "0"*32)
    body = tpl.replace("MD5LINE", line).replace("{B}", str(B)).replace("{L}", str(L)).replace("{P}", str(P))
    full = head + body
    Pb = len(full[: full.index("- **md5（本行之前")].encode("utf-8"))
    if Pb == P: break
    P = Pb
line = '- **md5（本行之前 %d B）**：`%s`' % (P, "0"*32)
body = tpl.replace("MD5LINE", line).replace("{B}", str(B)).replace("{L}", str(L)).replace("{P}", str(P))
full = head + body
b = full.encode("utf-8")
prefix = b[: len(full[: full.index("- **md5（本行之前")].encode("utf-8"))]
M = hashlib.md5(prefix).hexdigest()
body = tpl.replace("MD5LINE", '- **md5（本行之前 %d B）**：`%s`' % (P, M)).replace("{B}", str(B)).replace("{L}", str(L)).replace("{P}", str(P))
full = head + body
p.write_bytes(full.encode("utf-8"))
b = p.read_bytes(); t = b.decode("utf-8")
print("FINAL bytes=", len(b), " lines=", t.count("\n"), " full_md5=", hashlib.md5(b).hexdigest())
print("prefix_md5=", M, " at offset", P)
print("crlf=", b.count(b"\r\n"), " cr=", b.count(b"\r"), " ufffd=", t.count("\ufffd"),
      " ctrl=", [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"])
print("selftest prefix md5:", hashlib.md5(b[:P]).hexdigest(), "== M", hashlib.md5(b[:P]).hexdigest()==M)
print("tail:"); print(t[-700:])
