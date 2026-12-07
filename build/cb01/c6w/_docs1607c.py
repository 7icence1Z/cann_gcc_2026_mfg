# -*- coding: utf-8 -*-
import hashlib, io
R = r"D:\cann_gcc_2026_mfg"
N = R + r"\ops\radius\v1607-rowvec\NOTES.md"
V = R + r"\build\cb01\c6w\V1607.md"

SEC_N = '''

### 10.8 🔴 红点被推翻重写：**不是 shim 缺原语，是「定义在内联 kernel 之后」**

按 lead 第 8 轮派工，在 `build/cb01/c6w/_gate_rowvec64.py` 里**只在临时副本**上拼薄垫片（`_tmp64/`，`build/research/2dtile/**` 一个字节没动）。
结果**推翻了 10.7 的定论**：

1. `_suite_pc/_tu_v1607-rowvec_B.cpp` **L1985–1994 本来就定义了** `Cast(LocalTensor<int64_t>, const LocalTensor<int32_t>&, RoundMode, int32_t)`
   （逐元素语义）—— **那份 shim 有 int64 目的地**。
2. 但它在**内联 kernel 之后**（kernel 主体 ≈ L947–1972）⇒ 我的调用点 L1852/L1855 **看不见它**，报错列表只列到 L248/L253 的
   `float↔half` 两条候选。**⇒ 这是声明顺序问题（declaration-after-use），不是盲点第 17 类的「缺原语」。**
3. 修复 = 在临时副本里、kernel 之前插 **4 行前置声明**（`_gate_rowvec64.py` 的 `DECL`）：
   ```cpp
   namespace AscendC { inline void Cast(LocalTensor<int64_t>, const LocalTensor<int32_t>&, RoundMode, int32_t); }
   ```
   插在 L526（`}  // namespace AscendC` 之后）⇒ **父包与子包都编译通过**，且**实现用的是 TU 自带那一份**（不重复实现）。

**⚠️ 门禁声明（写死）**：`_gate_rowvec64` 的绿是在**「原 shim + 本地补的前置声明」**上取得的，**不是原门禁的绿**；
原门禁 `_suite_vec` / `_suite_pc` 的 B TU 对 v1607 **仍红**（它们把定义放在后面，我无权改冻结区）。
平台侧依据仍是 **`v809` 判题 8/8 Pass**（`AGENTS §0.8.1`）。
**别把补丁门禁的绿当成真门禁的绿 —— 这是 `AGENTS §4(d)`「本地门禁零校验能力」的第二次实例。**

### 10.9 父↔子逐字节对拍：**尚未取得有效读数**

`_gate_rowvec64.py` 现在能编译父/子两个 B TU 并逐用例跑（`bn=40`），但**驱动参数不完整**：
exe 用法是 `<case> <out> <col> [bn] [qblk] [probe] [bhead]`，我只给了 `bn`。
762 条历史用例里 **74 条逐字节一致**，失败集**集中在 `*.cells-*`**（c4/c5 走 cells 臂，我根本没改那段代码）
⇒ **是驱动不完整造成的假红，不是机制错**。⇒ **本包语义仍未证**，下一步必须：
① 只跑 `RadiusGridScan` 覆盖的用例（排除 `cells-`），② 按 `v1032_pc.py` 的实参把 `qblk/probe/bhead` 补齐（照抄它的调用），
③ 再跑 `ignSame=0/1` 两个世界与 `cntq%8!=0` / `nhx<16` 两个回退用例。

### 10.10 交叉引用（lead 第 8 轮要求，父包不动）
真 c3 判题形状 `m≈1500`、`B=40` ⇒ `nqMax=38` ⇒ `nslotMax=2432 < 4096` ⇒ **`segGate` 本来就假**
（出处：`v940` L1812 注释 + `armWorth` 复算 `−1010.2`）。
`v1604/NOTES.md` §4.5 表里 c3 那行的 `nqMax=512 / nslotMax=32768` 是**夹具**形状；`kk = a.k` **无钳位** ⇒ **不许跨夹具引用 `kk`**。
'''

SEC_V = '''

---

## 八、第 8 轮：薄垫片跑出来的**反结论**（追加，覆盖第七节第 2 步）

**红点的真因不是「shim 缺 int64 `Cast`」，而是「有，但定义在内联 kernel 之后」。**

| 事实 | 证据 |
|---|---|
| 那份 TU **有** `Cast(int64←int32)` | `_suite_pc/_tu_v1607-rowvec_B.cpp` **L1985–1994**，逐元素语义 |
| 但 kernel 在它**前面** | kernel 主体 ≈ L947–1972；我的调用点 L1852/L1855 ⇒ declaration-after-use |
| 报错只见 `float↔half` 候选 | L248/L253 是**当时可见**的两条，不是全部 |
| 补 4 行**前置声明**后 | **父包与子包都编译通过**，实现仍用 TU 自带那一份（不重复实现） |

**门禁口径（写死）**：`_gate_rowvec64` 的绿 = **「原 shim + 本地前置声明」上的绿，不是原门禁的绿**；
原门禁 B TU 对 v1607 **仍红**（冻结区不能改）。平台依据 = `v809` 判题 8/8 Pass。

**父↔子对拍目前无效**：exe 用法 `<case> <out> <col> [bn] [qblk] [probe] [bhead]`，我只传了 `bn`；
762 条里 74 条一致，失败集集中在 `*.cells-*`（c4/c5 的 cells 臂，我未改）⇒ **驱动不完整造成的假红**。
⇒ **下一步三件事**：按 `v1032_pc.py` 的实参补齐 `qblk/probe/bhead` → 只跑 `RadiusGridScan` 覆盖的用例 →
补 `ignSame` 0/1、`cntq%8≠0`、`nhx<16` 三个世界。

**新增文件**：`build/cb01/c6w/_gate_rowvec64.py`（临时副本对拍器）、`build/cb01/c6w/_tmp64/`（产物）。
**`build/research/2dtile/**` 一个字节没动**（只在内存里读 TU，写的是 `_tmp64/` 副本）。
'''

for path, sec, mark in ((N, SEC_N, '### 10.8'), (V, SEC_V, '## 八、第 8 轮')):
    t = io.open(path, encoding='utf-8', newline='').read()
    assert '\r' not in t
    if mark in t:
        print("skip:", path); continue
    io.open(path, 'w', encoding='utf-8', newline='\n').write(t + sec)
    b = io.open(path, 'rb').read()
    print("%-24s %6d B  CRLF=%d  md5=%s" % (path.split('\\')[-1], len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))
print("RESULT: DOCS OK")
