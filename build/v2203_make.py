# -*- coding: utf-8 -*-
# =============================================================================
# v2203-c6-csr-fix 的**生成器**（父包 v2202-c5-cidfold，逐字节继承 4 文件后打 6 个补丁）
#
#   纪律：本脚本**只新建** ops/radius/v2203-c6-csr-fix/ 与 build/v2203_*；
#         父包与任何既有包一个字节都不动（跑完会复核父包 md5）。
#         文字一律 `newline='\n'` 写出，写完立刻数 `\r\n`（必须 0）。
#   每个补丁都是 `old` 在父包里恰好出现 1 次的字面替换；不唯一就整体失败，绝不半写。
# =============================================================================
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
KD = os.path.join(ROOT, 'ops', 'radius')
PAR = 'v2202-c5-cidfold'
PKG = 'v2203-c6-csr-fix'
SRC = os.path.join(KD, PAR)
DST = os.path.join(KD, PKG)

FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

PAR_MD5 = {'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
           'op_kernel/radius.cpp': '9aa1f389486ca725695c75c85960a07e',
           'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
           'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde'}

# ============================ kernel 补丁（5 处） ============================
K_PATCH = []

# ---- K1 准入：把 kW 的 k 窗从 [9,31] 放宽到 [3,63]（c6 真身 k in {3..7}）----
K_PATCH.append((
    '    const bool kAny = false;\n',
    '''    // ===== [v2203] 唯一变量：kW 档的「准入 + 布局」一起钉回 c4/c5 真机验证过的那一套 =====
    //   v2122 把 kAny 整体关掉（T32 止损）后，v2157/v2166/v2172/v2173/v2175/v2176/v2178/v2179/
    //   v2181/v2182/v2183/v2193 十二发都在"只重开准入"之外**同时**改了 kW 的布局搜索
    //   （垫存区 stg / H 组搬 o1 / 查询面拆到 o1 / C<1024 的阶梯档）⇒ 每一发的 RE 都不可归因。
    //   本包的准入与父包**同一式子**，只把 `k >= 9` 改成 `k >= 3`、`k <= 31` 改成 `k <= 63`
    //   （n 窗 [4096,8192]、m 窗 [1024,131072]、kW 判据全部逐字保留）。
    const bool kAny = ((DD == 2) && !FP16 && ((a.k & 7) != 0) &&
                       (a.k >= 3) && (a.k <= 63) && (a.n >= 4096) && (a.n <= 8192));
'''))

# ---- K2 m 上限：从 `!kAny` 块里提出来（kAny 形状保持父包完全相同的 m 窗）----
K_PATCH.append((
    '''    if (!kAny) {
        if (a.n < 4096) { return false; }
        if (a.m > 131072) { return false; }
''',
    '''    // [v2203] `kAny` 是新放的形状，父包的 `m <= 131072` 天花板必须对它同样生效（否则新批会
    //   多出一个"从未判过"的大 m 区）；式子与位置都没变，只是把它从 `!kAny` 块里提到外层。
    if (a.m > 131072) { return false; }
    if (!kAny) {
        if (a.n < 4096) { return false; }
'''))

# ---- K3 布局：kW 只允许第 0 档（Gs=32 / C=1024）----
K_PATCH.append((
    '''            bool picked = false;
            for (int32_t ci = ci0; ci < 5 && !picked; ++ci) {
''',
    '''            bool picked = false;
            //   [v2203 · 布局钉 1/3] kW 只允许第 0 档 `Gs=32 / C=1024`：这正是 c4/c5 在判题机上
            //   跑了十几发、逐字节同形的那一套（`C=1024`、每核切片 `sLen in [24,32]`、`G=32`）。
            //   `C in {576,256,144,64}` 在真机上**一次都没被执行过**：v2102 之前 C 是常量
            //   1024/1000；v2102 起才有阶梯，而阶梯是按容量给 !kW 档用的（c3 的 C=256 是 fp16
            //   档、走另一条 fp16 分支）。⇒ kW 一律不许落到这些档上。
            const int32_t ciHi = kW ? 1 : 5;
            for (int32_t ci = ci0; ci < ciHi && !picked; ++ci) {
'''))

# ---- K4 布局：kW 不许把 H 组搬 o1 ----
K_PATCH.append((
    '                const int32_t hN = f16s ? 1 : 2;              // fp16 档必须 H 搬 o1（父包不变）\n',
    '''                //   [v2203 · 布局钉 2/3] kW 也不搬 H 组（`hInO1=false`）。`hInO1=true` 只在 fp16 档
                //   被真机跑过；对 kW 它会把 `gBB/gPH/gQH` 落到 `o1` 上，而 `o1 = o0 + m*k*8`，
                //   阶段 2/3 对 `gPH/gQH` 的写是 `C*4` B 的跨格写 —— 只要 `o1` 的 32 B 相位一变
                //   就是整片 GM 写错位（AGENTS §4.1）。父包 v2202 的入口门 `o1 & 63 == 0` 恰好
                //   把它挡在"永远对齐"上，但那是**副作用**，不是设计；本包显式禁止这一态。
                const int32_t hN = (f16s || kW) ? 1 : 2;       // fp16 档必须 H 搬 o1（父包不变）
'''))

# ---- K5 布局：kW 只走 stg=false（kScal ⇒ o1 行逐命中标量写）----
K_PATCH.append((
    '''                    const int32_t sN = kW ? 2 : 1;            // kW 才有垫存区 / 标量写两态
                    for (int32_t si = 0; si < sN && !picked; ++si) {
''',
    '''                    const int32_t sN = kW ? 2 : 1;            // kW 才有垫存区 / 标量写两态
                    //   [v2203 · 布局钉 3/3] kW 从 `si=1` 起搜 ⇒ 只可能 `stg=false`（`kScal=true`，
                    //   o1 行逐命中标量写，不受 32 B 规则约束）。`si=0` 的垫存区那一态正是 v2122
                    //   记录的 T31 `507015` 来源：批量 DMA 长度 `nb*kk*8` 只有 `nb % qa == 0` 才齐
                    //   32 B，而 kW 的 `qa` 又由 `kAln` 决定 ⇒ 两处耦合，判题机上从未跑通过。
                    const int32_t si0 = kW ? 1 : 0;
                    for (int32_t si = si0; si < sN && !picked; ++si) {
'''))

# ============================ host 补丁（1 处） ============================
H_PATCH = [(
    '''        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= 4096) && (n <= 16777216) &&
                                (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&
                                ((((f16d2 && (k >= 16)) || (k >= 32)) &&
                                  (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (k >= 9) && (k <= 31))) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);
        const uint32_t USE_CSR = csr_shaped ? 1u : 0u;
''',
    '''        //   [v2203] 与 kernel L4041-4061 的准入**同形**：唯一差别是 kW 那一支的 `k` 窗
        //   `[9, 31] -> [3, 63]`（c6 真身 k in {3..7}）。`!kW` 支逐字保留 ⇒ 既有形状的
        //   `USE_CSR` 逐位不变（多开的形状恰好是 kernel 新放进来的那一批，一条不多）。
        const bool csr_frame = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                               ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                               (r > 0.0f) && (r * r <= 3.402823466e38f);
        const bool csr_shaped = csr_frame && (n >= 4096) && (n <= 16777216) &&
                                (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&
                                ((((f16d2 && (k >= 16)) || (k >= 32)) &&
                                  (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (kW_h ? ((k >= 3) && (k <= 63)) : ((k >= 9) && (k <= 31)))));
        const uint32_t USE_CSR = csr_shaped ? 1u : 0u;
''')]


def rd(p):
    with io.open(p, 'rb') as f:
        return f.read()


def main():
    if os.path.exists(DST):
        raise SystemExit('目标目录已存在，拒绝覆盖: %s' % DST)
    # 父包 md5 复核（父包是冻结件）
    for rel, want in PAR_MD5.items():
        got = hashlib.md5(rd(os.path.join(SRC, rel))).hexdigest()
        if got != want:
            raise SystemExit('父包 %s md5 变了: %s != %s' % (rel, got, want))
    print('父包 %s 4 文件 md5 全部与台账一致' % PAR)

    os.makedirs(DST)
    for rel in FILES4:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)

    # ---------------- kernel ----------------
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = rd(kp).decode('utf-8')
    for i, (old, new) in enumerate(K_PATCH, 1):
        c = t.count(old)
        if c != 1:
            raise SystemExit('K%d 锚点出现 %d 次（必须 1）' % (i, c))
        t = t.replace(old, new)
        print('  K%d 打上（+%d B）' % (i, len(new) - len(old)))
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)

    # ---------------- host ----------------
    hp = os.path.join(DST, 'op_host', 'radius.cpp')
    h = rd(hp).decode('utf-8')
    for i, (old, new) in enumerate(H_PATCH, 1):
        c = h.count(old)
        if c != 1:
            raise SystemExit('H%d 锚点出现 %d 次（必须 1）' % (i, c))
        h = h.replace(old, new)
        print('  H%d 打上（+%d B）' % (i, len(new) - len(old)))
    with io.open(hp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(h)

    # ---------------- 自检 ----------------
    print()
    tot = 0
    bad = 0
    for rel in FILES4:
        b = rd(os.path.join(DST, rel))
        tot += len(b)
        crlf = b.count(b'\r\n')
        ctrl = sum(1 for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t')
        if crlf or ctrl:
            bad += 1
        print('  %-32s %7d B  md5=%s  CRLF=%d  CTRL=%d'
              % (rel, len(b), hashlib.md5(b).hexdigest(), crlf, ctrl))
    print('  4 文件合计 %d B（上限 390000，余 %d）%s' % (tot, 390000 - tot, '' if tot < 390000 else '  <<< 超'))
    if bad or tot >= 390000:
        raise SystemExit('自检失败')
    print()
    print('生成完毕：ops/radius/%s' % PKG)


if __name__ == '__main__':
    main()
