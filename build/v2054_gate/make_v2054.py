# -*- coding: utf-8 -*-
"""make_v2054.py —— 生成 `ops/radius/v2054-us4-ycast`（v2053-t6-combo + µs4 fp16 y 向量 Cast）。

血统：`ops/radius/v2053-t6-combo`（T6 刚验 8/8 Pass，c3 66.2 / c6 216.3 µs）**整目录复制**，
只改 `op_kernel/radius.cpp` 一个文件；其余 3 个文件逐字节复制（md5 必须与血统相同）。

唯一变量（逐条见 NOTES.md §1）：
  A. `RadiusSmallDirect` 里 fp16 的 y：逐点标量解码 `RadiusHalf2Float(rawYu.GetValue(…))`
     → 第 3 步整批一条向量 `Cast(half→float)` 到 `rawYf`（借 `oRAWH`），循环里 3 次 UB 标量读。
     形态逐字取自 `ops/radius/v2044-us4-c2fix`（L2913 / L3073-3084 / L3262-3267）。

附带（仅注释，零有效代码改动）：为守住 4 文件合计 < 390 000 B，把 `RadiusSmallDirect` 里
**重复/被后文取代**的历史注释压缩成短版。每一处删除/替换前都断言"该行是注释行"，
生成后再用"去注释代码指纹"与血统逐行对拍（见 _codediff.py）。

⚠️ 所有行号都是**血统**（v2053）行号；改动用血统行号、严格**自下而上**应用。

用法： python -B build\\v2054_gate\\make_v2054.py
"""
import hashlib
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v2054-us4-ycast'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2053-t6-combo')
DST = os.path.join(ROOT, 'ops', 'radius', PKG)
KS = os.path.join('op_kernel', 'radius.cpp')

BUDGET = 390000

# ---------------------------------------------------------------- 源/目标
raw = open(os.path.join(SRC, KS), 'rb').read()
assert b'\r\n' not in raw, '血统 kernel 含 CRLF'
text = raw.decode('utf-8')
lines = text.split('\n')          # 末尾空串在 split 里保留
assert lines[-1] == '', 'kernel 必须以单个 \\n 结尾'
body = lines[:-1]                 # 有效行（0-based）


def L(n):
    """1-based line text（血统行号）。"""
    return body[n - 1]


def chk(lo, hi, why):
    """断言 [lo,hi] 全是注释行（lstrip 以 // 开头）。"""
    for n in range(lo, hi + 1):
        s = L(n).lstrip()
        assert s.startswith('//'), 'L%d 不是注释行（%s）：%r' % (n, why, L(n)[:80])


def sub(start, end, new_lines, why, code=False):
    """用 new_lines 替换 1-based [start,end]。code=False ⇒ 断言被替换的都是注释行。"""
    if not code:
        chk(start, end, why)
    body[start - 1:end] = new_lines


def ins_after(n, new_lines):
    """在 1-based 行 n 之后插入。"""
    body[n:n] = new_lines


# ================================================================ 血统锚点
assert L(2734).strip().startswith('__aicore__ inline bool RadiusSmallDirect')
assert L(2903).lstrip().startswith('//   [v1952] `ixi`')
assert L(2918).lstrip().startswith('//   [v2025')
assert L(2927).lstrip().startswith('//     取值走 `RadiusHalf2Float(uint16_t)`')
assert L(2928).strip().startswith('LocalTensor<float>    rawY')
assert L(2929).strip().startswith('LocalTensor<uint16_t> rawYu')
assert L(2967).lstrip().startswith('//   ===== [v2025')
assert L(3019).strip() == 'SetFlag<HardEvent::MTE2_V>(0);'
assert L(3022).strip().startswith('Cast(raw, rawH, RoundMode::CAST_NONE')
assert L(3024).strip() == '}'
assert L(3143).strip().startswith('const uint32_t yb =')
assert L(3144).strip() == 'if constexpr (FP16) {'
assert 'RadiusHalf2Float(rawYu.GetValue(yb))' in L(3147)
assert L(3150).strip() == '} else {'
assert L(3151).strip() == 'yy0[t] = rawY.GetValue(yb);'

# ================================================================ 改动（严格自下而上）
# ---- A1 [唯一变量] 批量循环的 fp16 分支：改为读整批 Cast 的结果
sub(3144, 3149, [
    "                if constexpr (FP16) {",
    "                    //   [v2054] 第 3 步已把整批 y 一次 `Cast` 到 `rawYf`（逐位等价见第 3 步注释）⇒",
    "                    //   这里只做 3 次 UB 标量读（≈7 cycle/次），不再逐点跑标量解码。",
    "                    yy0[t] = rawYf.GetValue(yb);",
    "                    yy1[t] = rawYf.GetValue(yb + 1u);",
    "                    yy2[t] = (DD == 3) ? rawYf.GetValue(yb + 2u) : 0.0f;",
], '批量循环 fp16 分支', code=True)

# ---- C9 lane 序号警告（压缩：保留结论 + 踩坑症状）
sub(3138, 3142, [
    "                //   ⚠️ lane 序号必须带 `q0`：DMA 搬的是本核 `[qs0*DD, qs1*DD)`，批内第 `t` 条的",
    "                //   全核序号 = `q0+t`（`ign`/`big` 两格曾在这里错成整行点号全错）。",
], 'lane 序号警告')

# ---- C8 `Tb` 容量（压缩：保留容量式与两档，删逐档表格）
sub(3108, 3114, [
    "    //   ===== [v2006 · 动作 2/3] 批量宽度 `Tb = min(4, 4096 / as)` =====",
    "    //   容量式 `Tb*as <= 4096` 个 float/bit（`d2`/`tt` 各 16 KB、`oMK` 512 B），不是\"某条 op 最多几条\"；",
    "    //   `as >= 64` 恒成立 ⇒ `Tb >= 2`；`as <= 1024` ⇒ `Tb = 4`（c1/c7 `al = 448` ⇒ `as = 512`）。",
], 'Tb 容量')

# ---- C7 `cS`/`qv` 两块栈（压缩：保留"必须落成栈"与 1024 容量）
sub(3094, 3103, [
    "    //   [v1998] `oIX`（三次 `Gather` 之后已死）零新增 UB 复用成两块 float 栈：`cS` 压实结果行栈、",
    "    //   `qv` 行常量 `qi+1`（魔数链③的乘数向量），各 1024 float = 4 KB。",
    "    //   ⚠️ 必须落成\"栈\"：`GatherMask` 写出长度 `selv` 可到 `nvu`，**大于行宽 `kk8`** ⇒ 不能直接按行",
    "    //     塞进 `kk8` 宽的栈（会踩下一行）。声明长度按真容量 1024（入口闸保证 `tot8 = nq*kk8 <= 1024`）。",
], 'cS/qv 栈')

# ---- C6 y DMA 搬迁账（压缩：只留"为什么仍要这道 PIPE_ALL"）
sub(3078, 3084, [
    "    //   ===== [v2025] y 批量 DMA 已在第 1 步发射；这里只保留父包那一道 `PIPE_ALL` =====",
    "    //   理由：下面循环要**标量** `GetValue` 读 y，而 `HardEvent` 里没有 `MTE2_S`（桩也没有）",
    "    //   ⇒ 保留含 S 的兜底屏障。实际代价 ≈ 1 道屏障（≈1.04 cycle）—— DMA 早已完成。",
], 'y DMA 搬迁账')

# ---- C5 解交错两支（压缩：硬事实 + 写序警告全保留）
sub(3025, 3035, [
    "    //   ===== [v2006 · 动作 4] 解交错：`DD == 2` 走 `GatherMask`，`DD == 3` **原样保留 `Gather`** =====",
    "    //   硬事实（判题机读数，不许违反）：`v1992` 在 `DD == 3` 上换 `GatherMask` ⇒ c1/c7 **反慢 +0.5..+1.0 µs**",
    "    //   ⇒ `DD == 3` 一个字节都不动（连 `PipeBarrier` 位置都不动）。`DD == 2` 的掩码是与字无关的常量",
    "    //   （`32w` 恒偶数 ⇒ bit b 置位 ⟺ `b % 2 == p`，LSB-first 由 `v653-bitscan` 判题实证）。",
    "    //   ⚠️ 写序必须跟着换：`GatherMask` 按 32 B 粒度把垃圾铺到 `[nvu, nvu8)` ⇒ **投毒挪到它之后**，",
    "    //     且 `[nvu, nvu8)` 那 ≤7 个 lane 用标量 `SetValue` 补（否则 `CompareScalar` 假命中）。",
], '解交错两支')

# ---- A2 [唯一变量] 第 3 步：整批 y 的向量 Cast
ins_after(3024, [
    "    //   ===== [v2054 · µs4 唯一变量] fp16 的 y：整批 1 条向量 `Cast`，替掉 `nq*DD` 次标量解码 =====",
    "    //   父包在批循环里逐点调 `RadiusHalf2Float(rawYu.GetValue(yb))`（位运算 + 归一化 while 循环），",
    "    //   每次都串在 V→S 链上。这里换成一条硬件 `Cast(half→float)`，落点借 `oRAWH`（第 3 步",
    "    //   `Cast(raw, rawH, …)` 之后那块 fp16 缓冲已死）；`ynd <= YN` 由 `yUb` 闸保证。",
    "    if (FP16 && yUb) {",
    "        Cast(rawYf, rawYh, RoundMode::CAST_NONE, (int32_t)ynd);",
    "        PipeBarrier<PIPE_V>();",
    "    }",
])

# ---- C3 y DMA 提前发射标题（正文在下面那块；这里只留一行索引）
sub(2967, 2968, [
    "    //   ===== [v2025] y 的 GM→UB 批量 DMA 紧跟点数据 DMA 发射（落点独占 `oYDC`，见上面的声明块）=====",
], 'y DMA 提前发射标题')

# ---- C4 `as = ceil256(al)`（压缩：保留结论与代价，删逐档枚举）
sub(2939, 2950, [
    "    //   ===== [v2006 · 动作 2] 批量段步长 `as = ceil256(al)` =====",
    "    //   父包要求 `(al & 255) == 0` 才敢整批（`t*(al>>5)` 字偏移 / `t*al/8` 字节偏移必须是 32 B 倍数），",
    "    //   而 `al = ceil(n/64)*64` 只保证 64 的倍数（c1/c7 `al = 448` ⇒ 父包整批分支一次没跑过）。",
    "    //   本包把\"段长 `al`\"与\"步长 `as`\"解耦 ⇒ `as % 256 == 0` 恒成立、`as <= 2048`、`Tb >= 2`。",
    "    //   代价：每查询段尾多 `as-al < 256` 个 gap lane（`Mul`/`Add` 各多算一遍，毒尾不进掩码；",
    "    //   `GatherMask` 只读前 `ceil(n/8)*8 <= al` bit）⇒ 净省 `rem-1` 次 `CompareScalar` 与同数屏障。",
], 'as 步长')

# ---- A3 [唯一变量] UB 别名：rawYh（`oYDC` 的 half 视图）+ rawYf（`oRAWH` 的 fp32 落点）
ins_after(2929, [
    "    LocalTensor<half>     rawYh(TPosition::VECCALC, oYDC,  YN);  //   [v2054] `oYDC` 的 half 视图（`Cast` 源）",
    "    LocalTensor<float>    rawYf(TPosition::VECCALC, oRAWH, YN);  //   [v2054] y 的 fp32 落点（`Cast(raw,rawH)` 后 `oRAWH` 已死）",
])

# ---- A4 [唯一变量] `rawYu` 取值说明：改写为向量 Cast 版
sub(2927, 2927, [
    "    //   [v2054 · µs4] fp16 的 y 不再逐点走 `RadiusHalf2Float(rawYu.GetValue(…))`：第 3 步在",
    "    //   `Cast(raw, rawH, …)` 之后紧接着整批 `Cast` 到 `rawYf`，循环里只做 3 次 UB 标量读。",
    "    //   逐位等价：硬件 `Cast(CAST_NONE)` 的半→单转换与 `RadiusHalf2Float` 同值；NaN payload 差异",
    "    //   也只影响 `CompareScalar(LE)` 的\"是否 NaN\"判定，两条路都判**不命中** ⇒ 判决不变。",
], 'rawYu 取值说明')

# ---- C2 `rawY`/`rawYu` 独占 `oYDC` 的理由（`oYDC` 常量声明处已逐条写过）
sub(2918, 2922, [], 'rawY/rawYu 落点理由（与 oYDC 声明处重复）')

# ---- C1 `ixi`→`ixf` 历史说明（同一事实在 `ixf` 使用点第 2 步注释里重复）
sub(2903, 2904, [], 'ixi→ixf 历史说明（与第 2 步重复）')

# ================================================================ 写出
new_text = '\n'.join(body) + '\n'
assert '\r\n' not in new_text
os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)
os.makedirs(os.path.join(DST, 'op_host'), exist_ok=True)
with open(os.path.join(DST, KS), 'w', encoding='utf-8', newline='\n') as f:
    f.write(new_text)
for other in (os.path.join('op_host', 'radius.cpp'),
              os.path.join('op_kernel', 'radius_tiling.h'),
              os.path.join('op_kernel', 'tiling_key_radius.h')):
    with open(os.path.join(SRC, other), 'rb') as fi, open(os.path.join(DST, other), 'wb') as fo:
        fo.write(fi.read())

# ================================================================ 体检
tot = 0
print('== %s 四文件 ==' % PKG)
for rel in (os.path.join('op_host', 'radius.cpp'), os.path.join('op_kernel', 'radius.cpp'),
            os.path.join('op_kernel', 'radius_tiling.h'), os.path.join('op_kernel', 'tiling_key_radius.h')):
    b = open(os.path.join(DST, rel), 'rb').read()
    tot += len(b)
    print('  %-32s %7d B  CRLF=%d  md5=%s' % (rel.replace('\\', '/'), len(b),
                                               b.count(b'\r\n'), hashlib.md5(b).hexdigest()))
print('  %-32s %7d B   (< %d ? %s)' % ('TOTAL', tot, BUDGET, 'OK' if tot < BUDGET else 'FAIL'))
assert tot < BUDGET, '超过字节预算'
assert b'\r\n' not in open(os.path.join(DST, KS), 'rb').read()
print('RESULT: OK')
