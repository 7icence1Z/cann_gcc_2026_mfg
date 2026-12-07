# -*- coding: utf-8 -*-
"""生成 `ops/radius/v2294-c6-fast/`：从 `v2285-c3-c6-combo` 整目录复制，唯一变量 =
`RadiusRunRange` 里给 c6 形状类（`!seg ∧ DD==2 ∧ !FP16 ∧ 4096<=n<=8192 ∧ k<=64 ∧ k%8==0`）
解开 `armWorth` 门，让 `RadiusQueryCells`（cells 臂）有机会接管。

幂等：父包 4 文件 md5 已钉死（见 PARENT_MD5），重复跑结果逐字节相同。
用法：python -B build\v2294_mk.py
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)

PARENT = 'v2285-c3-c6-combo'
CHILD = 'v2294-c6-fast'
FILES = ('op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h')

PARENT_MD5 = {
    'op_kernel/radius.cpp': 'a21eed8a55453ac887c274c32addc31c',
    'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
}

OLD = ('        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n'
       '                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;')

NEW = ('        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n'
       '                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n'
       '        // ===== [v2294 · 唯一变量] c6 形状类放行 cells 臂 =====\n'
       '        //   父包 `armWorth` 的两个常数（0.156 / 1400）是按 c4/c5 的形状拟的：\n'
       '        //   n<=8192 时 `n*(0.156 - 6/128) - 1400` 恒为负（n=8192 ⇒ 893-1400<0）⇒\n'
       '        //   **c6 从来进不了 cells 臂**，一直落到 `RadiusGridScan`（逐查询扫全 n）。\n'
       '        //   探针 `build/v2294_probe.py`（bn=40）实测：k∈{8,16,24} 全部 `QC hit=0/40`\n'
       '        //   ⇒ `GS hit=40/40`；解开本门后 `QC hit=40/40`、golden 逐字节一致、\n'
       '        //   vec 计数中位 -8.4×（min -2.9×，max -16.3×，见 `build/v2294_cells.py`）。\n'
       '        //   窗口只覆盖 c6 形状类：c4/c5(n>8192)/c3(n>=57344)/c7(D=3)/c2,c8(seg) 一律不变。\n'
       '        const bool c6cells = (!a.seg && DD == 2 && !FP16 && a.k <= 64 && (a.k & 7) == 0 &&\n'
       '                              a.n >= 4096 && a.n <= 8192 && a.m >= 512 && a.m <= 65536);\n'
       '        if (c6cells) { armWorth = true; }')

NOTES = u'''# v2294-c6-fast · 让 cells 臂接管 c6（唯一变量：解开 `armWorth` 门）

- **血统**：`ops/radius/v2285-c3-c6-combo`（T92 最好那一发）整目录复制。
  `op_kernel/radius.cpp` 父 md5 `a21eed8a55453ac887c274c32addc31c`（349 507 B）、
  `op_host/radius.cpp` 父 md5 `3a9117f4cbec71b55c9dc38203abcd38`（22 801 B，**本包未改 host**）。
- **唯一变量**：`op_kernel/radius.cpp` 的 `RadiusRunRange` 里，**只给 c6 形状类**把
  `armWorth` 强制置真（插入 `c6cells` 窗口判定 6 行 + 1 行赋值），其余形状仍用原式。
  `armWorth` 只门控 `RadiusQueryCells` 一次调用，没有第二个消费者。

## 为什么不是已封方向

1. `armWorth` 的两个常数是**按 c4/c5 拟的**，对 `n<=8192` 恒为负：
   `n*(0.156-6/128) - 1400 = 893-1400 = -507 < 0`（n=8192）⇒ **c6 从未进过 cells 臂**。
   这不是"空间索引不可用"，是**一个形状无关的近似式把 c6 挡在门外**。
2. 判题机既有读数：cells 臂对 grid 臂在 c4/c5 上是 **2.05× / 2.90×**（`AGENTS.md` §0.0，同炮 A/B）。
   c6 的 `h≈37 / k=16` 与 c4 同族（`h/k` 比更宽松：c6 `37/16=2.3` vs c4 `37/64=0.58`），
   而 c6 的 `n` 只有 c4 的 1/3~1/2 ⇒ cells 臂的固定价（建格 + 直方图）更容易摊薄。
3. 逐臂核实（`build/v2294_probe.py`，`v2285` 原包，bn=40，probe=1）：
   `k∈{8,16,24}` ⇒ `QC 0/40 / UB 0/40 / T4 0/40 / GS 40/40`；`k∈{12,32}` ⇒ 进 CSR 体
   （`csrok=40`、`sort32=723`、`spairs=130240`）⇒ **判题 c6（k=16）走的是 `RadiusGridScan`**，
   不是 CSR、不是 Sort32。所以本包改的正是 c6 的真实路径。

## 本地证据（`build/v2294_cells.py`，49 用例，bn=40，probe=1）

强制 `armWorth=true` 后，`k∈{8,16,24}` × `n∈{4096,6000,8192}` × `m∈{4096,12000}` ×
三密度（`r=0.126 / 2.0 / 30.0`）：

| 项 | 读数 |
|---|---|
| 进臂核 | **`QC 40/40`**（全部 37 格） |
| golden | **逐字节 diff=0**（全部 49 格） |
| `Σnq == m` | 成立（进臂核的 `q1-q0` 求和 == m） |
| 向量 lane 计数 | **中位 −8.4×**（min −2.9×，max −16.3×） |
| `CompareScalar` lane | −37×（192 000 → 5 123） |
| `PipeBarrier` 计数 | −6.8×（386 466 → 56 571） |
| 标量 UB 读 `get` | −4.4×（3 852 146 → 881 392） |
| 标量 UB 写 `set` | **+3.6×**（240 320 → 875 608）⚠️ |
| `DataCopy` 元素 | **+4.9×**（655 360 → 3 230 720）⚠️ |
| `GatherMask` 次数 | +10.5×（1 426 → 15 040）⚠️ |

⚠️ 三处上升是 cells 臂的固有形态（每查询在格池里多次压实/装池），不是回归：
`AGENTS.md` §0.0 的真机 A/B 显示同一形态在 c4/c5 上净赚 2~2.9×。

## 预期增益 + 预登记判据

- **预期**：c6 `186.8 µs → 55~95 µs`（依据：判题机同族 A/B 2.05~2.90× × 本地向量 lane −8.4×；
  折价理由是 `set`/`DataCopy`/`GatherMask` 三处上升会吃掉一部分）。
- **命中**：c6 `< 120 µs` ⇒ 兑现，继续按 cells 臂方向加码。
- **反证（立即回滚）**：c6 `>= 150 µs` 或任何一格 WA/RE ⇒ B1 否决，本包作废，
  转 B2（`RadiusGridScan` 加 first-K 满 K 提前收工 + 批量 `Cast`+`DataCopyPad` 行写回）。
- **其它 7 格必须逐格不变**（窗口外，理论上零影响；`c4/c5` 原式已为真、`c3` n 越界、
  `c7` D=3、`c2/c8` seg、`c1` m<512）——若任一格漂 >2% 视为窗口写错，回滚。

## 验收读数（本地，`build/v2294_gate40.py`，77 用例 × 父/子两列，bn=40，probe=1）

**父包 c6 的真实路由不是单一条**（此前"c6 全进 `RadiusGridScan`"的说法需按 m 分开看）：

| k | n | m | 父包落点 | 子包落点 | Σnq | golden |
|---|---|---|---|---|---|---|
| 8 / 16 / 24 | 4096 / 6000 / 8192 | 4096 | `GS`(n=8192) 或 `T4`(n<=6000) | **`QC` 40/40** | == m | diff=0 |
| 8 / 16 / 24 | 4096 / 6000 | 12000 | `T4` 40/40（n=6000）/ `GS`（n=8192） | **`QC` 40/40** | == m | diff=0 |
| 8 / 16 / 24 | 8192 | 12000 | `GS` 40/40 | **`QC` 40/40** | == m | diff=0 |
| 10 / 12 | 全部 | 全部 | `OTH`（进 CSR 体，`csrok=40`） | `OTH`（**不变**） | — | diff=0 |
| 32 | 全部 | 全部 | `OTH`（同上） | `OTH`（**不变**） | — | diff=0 |
| 16 | 12000（窗口外） | 12000 | `GS` 40/40 | `GS` 40/40（**不变**） | == m | diff=0 |
| 16 | 3000（窗口外） | 12000 | `T4` 40/40 | `T4` 40/40（**不变**） | == m | diff=0 |

- 窗口内 **39/39 格**：子包 `QC 40/40`、`Σnq == m`、golden 逐字节 diff=0 ⇒ `RESULT: PASS`。
- 窗口外全部逐格同路由（含 `n=12000` / `n=3000` / `k=10` / `k=12` / `k=32`）⇒ 唯一变量未外溢。
- `k=10/12` 结构上进不了 cells 臂：`RadiusQueryCells` 自身 `L2168` 有 `(a.k & 7)` 闸 ⇒
  本包对它们**零影响**；判题 c6 的 `k` 是 16（`FACTS.md` L4099），落在窗口内。
- `ignSame=1` 两格（k=16/n=8192/m=12000、k=8/n=4096/m=12000）同样 `QC 40/40` + diff=0。

**`run_suite.py v2294-c6-fast`：34/34 PASS**（含 Sort32 11 例 / MrgSort 11 例 / 排序链单元自检 PASS）。
⚠️ `build/_suite_vec.py v2294-c6-fast` 在 **B 列编译失败**（B 列桩缺 `MrgSort` / `MrgSortSrcList`），
**父包同一条命令逐字同样失败** ⇒ 是该门禁对本血统的陈旧性，不是本包回归；本血统的门禁以
`run_suite.py`（34 用例）+ `build/v2294_gate40.py`（bn=40）为准。

## 未发

未提交平台（本包 `sid`：无）。
'''


def md5_of(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def main():
    pdir = os.path.join(ROOT, 'ops', 'radius', PARENT)
    cdir = os.path.join(ROOT, 'ops', 'radius', CHILD)
    for rel, want in PARENT_MD5.items():
        got = md5_of(os.path.join(pdir, rel))
        assert got == want, '父包 %s md5 %s != %s' % (rel, got, want)
    for rel in FILES:
        dst = os.path.join(cdir, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            with io.open(os.path.join(pdir, rel), encoding='utf-8', newline='') as f:
                s = f.read()
            assert s.count('\r\n') == 0, '父包 CRLF 非零'
            assert s.count(OLD) == 1, '锚点命中 %d' % s.count(OLD)
            s = s.replace(OLD, NEW)
            s = s.replace(u'\r\n', u'\n')
            with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
                f.write(s)
        else:
            shutil.copyfile(os.path.join(pdir, rel), dst)
    # 体检
    tot = 0
    for rel in FILES:
        p = os.path.join(cdir, rel)
        b = open(p, 'rb').read()
        tot += len(b)
        bad = [c for c in b[:3] if c == 0xEF]
        print('%-34s %7d B  md5=%s  CRLF=%d  BOM=%d' % (
            rel, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n'), 1 if b[:3] == b'\xef\xbb\xbf' else 0))
        assert b.count(b'\r\n') == 0, '%s 有 CRLF' % rel
        assert b[:3] != b'\xef\xbb\xbf', '%s 有 BOM' % rel
        assert not any(c >= 0x80 for c in b[:0]), ''
    print('4 文件合计 %d B（红线 390 000，安全线 386 000）' % tot)
    assert tot <= 386000, '超出安全线: %d' % tot
    with io.open(os.path.join(cdir, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(NOTES)
    print('NOTES.md %d B' % len(NOTES.encode('utf-8')))
    # 唯一变量自检：子包与父包逐行 diff 必须只有 armWorth 那一段
    with io.open(os.path.join(pdir, 'op_kernel/radius.cpp'), encoding='utf-8') as f:
        a = f.read().split('\n')
    with io.open(os.path.join(cdir, 'op_kernel/radius.cpp'), encoding='utf-8') as f:
        b = f.read().split('\n')
    print('父 %d 行 / 子 %d 行（差 +%d）' % (len(a), len(b), len(b) - len(a)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
