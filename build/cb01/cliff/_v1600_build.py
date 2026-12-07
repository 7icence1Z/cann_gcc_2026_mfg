# -*- coding: utf-8 -*-
"""建 `ops/radius/v1600-iplane`：把 `i` 平面（`out[0,*]`）搬出查询内层。

父包 = `ops/radius/v940-c2vec`（kernel md5 3FDCDA816CE866E4E122719D2524F237 / 134063 B，冻结）。
只改 `op_kernel/radius.cpp` 三处（其余三个提交面文件逐字节复制）：
  A. `RadiusGridSink`：加 `bool vec`，`Put` 在 `vec` 时**只写 `j` 平面**；
  B. `RadiusGridScan`：`sk.burst = bs;` 之后按三条构造性条件算 `vecOK`；
  C. `RadiusGridScan`：chunk 尾（rot 循环闭合之后、空槽收尾之前）插一段
     `Duplicate<int32> + Cast<int64←int32>` 的**每查询一次向量扫描**，补 `[0, cntq)` 的 `i`。

幂等：每次从父包整目录重建。Windows 写盘一律 `newline='\\n'`。
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
PAR = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1600-iplane')
PAR_MD5 = '3FDCDA816CE866E4E122719D2524F237'
PAR_BYTES = 134063
FILES = [('op_kernel/radius.cpp', True), ('op_host/radius.cpp', False),
         ('op_kernel/radius_tiling.h', False), ('op_kernel/tiling_key_radius.h', False)]


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def rd(rel):
    with open(os.path.join(PAR, rel), 'rb') as f:
        return f.read()


# ---------- ⓪ 父包自检 ----------
kbytes = rd('op_kernel/radius.cpp')
assert len(kbytes) == PAR_BYTES, 'parent kernel bytes %d != %d' % (len(kbytes), PAR_BYTES)
assert md5(kbytes) == PAR_MD5, 'parent kernel md5 %s != %s' % (md5(kbytes), PAR_MD5)
print('父包 kernel OK  %s  %d B' % (PAR_MD5, PAR_BYTES))

src = kbytes.decode('utf-8')
assert '\r' not in src, '父包含 CR，先查换行'
lines = src.split('\n')

# ---------- A0. 本地 shim 前置声明（真机不编） ----------
A0_OLD = "struct RadiusGridSink {"
A0_NEW = """#if defined(FPGATE_LAND)
// [v1600] 本地门禁 shim 缺 `Cast(int64←int32)` 的**前置声明**（`#if` 包住 ⇒ 真机不编一个字节）：
//   真机 CANN 自带这个重载；本仓冻结的 `shim2dt.h` 只有 `float<->half` 两条。
//   父包 L1411 已经有同一个重载的**定义**（v809 抄来的），但它在 `RadiusGridScan` **之后**，
//   而 `RadiusGridScan` 是模板 ⇒ 定义点的普通名字查找看不到 ⇒ 本地编译报 no matching function。
//   ⇒ 这里只补一条声明，定义仍由父包那段提供（类型串逐字相同，不会重定义）。
namespace AscendC {
void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count);
}
#endif

struct RadiusGridSink {"""

# ---------- A. RadiusGridSink ----------
A_OLD = """struct RadiusGridSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    bool    burst;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        u0.SetValue(t, vi);
        u1.SetValue(t, vj);
    }
};"""
A_NEW = """struct RadiusGridSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    bool    burst;
    // [v1600 · 本包唯一变量] `vec` = 走「`i` 平面搬出查询内层」这条路：
    //   此时 `Put` **只写 `j` 平面**，`i` 平面由 chunk 尾的一次向量扫描整段补上（见 RadiusGridScan）。
    //   任一前置条件不满足 ⇒ `vec = false` ⇒ `Put` 逐字回父包的两条标量写（fail-closed）。
    bool    vec;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        if (!vec) { u0.SetValue(t, vi); }
        u1.SetValue(t, vj);
    }
};"""

# ---------- B. vecOK ----------
B_OLD = "        sk.burst = bs;\n"
B_NEW = """        sk.burst = bs;
        // [v1600] `i` 平面向量化的三条前置条件（全部是构造性事实，不是概率）：
        //   ① burst 臂 —— 非 burst 根本没有 UB 攒批缓冲，`Put` 走 GM 标量原路（父包行为）；
        //   ② `kk * 8` 是 32 B 的整数倍 ⇔ `kk % 4 == 0` ⇒ 第 q 行的 UB 基址
        //      `oW0 + q*kk*8` **恒 32 B 对齐**（AGENTS §4-1 的落盘粒度纪律，在 UB 侧按同一条守住）；
        //   ③ `kk <= NB` —— int32 中转表复用 `oIX` 死槽（容量 `NB` 个 int32），必须够长；
        //   ④ `a.m < 2^31` —— `(int32_t)(qbase + q)` 不得截断。
        const bool vecOK = (((kk * 8) & 31) == 0) && (kk <= (int64_t)NB) && (kk > 0) &&
                           (a.m <= (int64_t)2147483647);
        sk.vec = bs && vecOK;
"""

# ---------- C. chunk 尾向量扫描 ----------
C_OLD = """        }   // [v940] rot 循环闭合（head == 0 时段2 恒空 ⇒ 与原式同序）

        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----"""
C_NEW = """        }   // [v940] rot 循环闭合（head == 0 时段2 恒空 ⇒ 与原式同序）

        // ===== [v1600 · 本包唯一变量] `i` 平面搬出查询内层：chunk 尾一次向量扫描 =====
        //   契约（题面 L242–L312 / CONTRACT）：`out` 是 int64 `(2, E)`，row0 = `i`、row1 = `j`，
        //   **未命中槽位必须是 `(-1,-1)`** ⇒ `i` 平面**不是**"整行恒等于 i"：
        //   它是 `[0, cntq)` 上恒等于 `qbase+q`、`[cntq, kk)` 上恒等于 `-1`，而边界 `cntq`
        //   **依赖数据**（`r` / 命中集 / `ignore_same_index` 都会改它）。所以"整个批次一次铺好·零数据依赖"
        //   这个形态**不成立**；能搬出来的只是**命中前缀那段的标量 `SetValue`** ——
        //   它的值本身零数据依赖（恒为 `qbase+q`），且槽位连续。
        //   等价性（逐字节）：`-1` 铺底由 chunk 头的 L1130 `Duplicate(w0v,-1,2*nslot)` 覆盖全 `nslot`，
        //   这里只覆盖 `[0, cntq)` ⇒ 与父包"逐命中 `u0.SetValue(t, i)`"逐槽同值同址。
        //   原语链抄本文件 cells 臂 L1581–L1587（v809/v867，判题 8/8 Pass）：
        //   `Duplicate<int32>` + `Cast<int64←int32, CAST_NONE>`（符号扩展 = `(int64_t)i`，逐位相同）。
        //   `Duplicate<int64_t>` 真机不支持（本文件 L1450 明写）⇒ 必须走 int32 中转。
        if (sk.burst && vecOK) {
            LocalTensor<int32_t> iv(TPosition::VECCALC, oIX, (uint32_t)NB);
            for (int64_t q = 0; q < nq; ++q) {
                const uint32_t cq = (uint32_t)qct.GetValue((uint32_t)q);
                if (cq == 0u) { continue; }          // 全未命中 / r<=0：整行留 `-1`（父包同值）
                Duplicate(iv, (int32_t)(qbase + q), cq);
                PipeBarrier<PIPE_V>();
                LocalTensor<int64_t> r0(TPosition::VECCALC,
                                        (uint32_t)(oW0 + (uint32_t)(q * kk * 8)), (uint32_t)kk);
                Cast(r0, iv, RoundMode::CAST_NONE, (int32_t)cq);
            }
            PipeBarrier<PIPE_ALL>();                 // 向量写 UB → 下面 MTE3 读同一段
        }

        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----"""

out = src
for tag, old, new in (('A0', A0_OLD, A0_NEW), ('A', A_OLD, A_NEW), ('B', B_OLD, B_NEW), ('C', C_OLD, C_NEW)):
    n = out.count(old)
    assert n == 1, '锚点 %s 出现 %d 次（必须恰好 1 次）' % (tag, n)
    out = out.replace(old, new)
    print('锚点 %s 拼接 OK' % tag)

assert '\r' not in out, '产出含 CR'
assert out.count('vecOK') >= 3 and out.count('sk.vec') == 1 and out.count('[v1600') >= 3
assert 'if (!vec) { u0.SetValue(t, vi); }' in out

# ---------- 重建目录 ----------
if os.path.isdir(PKG):
    shutil.rmtree(PKG)
for rel, _ in FILES:
    d = os.path.join(PKG, os.path.dirname(rel))
    if not os.path.isdir(d):
        os.makedirs(d)

with io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)
for rel, _ in FILES[1:]:
    with open(os.path.join(PAR, rel), 'rb') as fi, open(os.path.join(PKG, rel), 'wb') as fo:
        fo.write(fi.read())

print('')
print('== v1600-iplane 四件 ==')
for rel, changed in FILES:
    with open(os.path.join(PKG, rel), 'rb') as f:
        b = f.read()
    same = 'SAME as v940' if b == rd(rel) else 'CHANGED'
    print('  %-32s %7d B  %s  %s' % (rel, len(b), md5(b), same))
o = out.split('\n')
print('')
print('  行数 %d（父包 %d，%+d）  CR=%d' % (len(o) - 1, len(lines) - 1, (len(o) - 1) - (len(lines) - 1),
                                          out.count('\r')))
for i, s in enumerate(o):
    if '[v1600' in s:
        print('  [v1600] 首现在 L%d' % (i + 1))
        break
