# -*- coding: utf-8 -*-
"""v1923-dma-tiling 的**独立编译测试**：用本机 g++ 实编实跑入口的 `tilUb` 解码逻辑。

为什么必须单开这一条（AGENTS §0.5 / §9 ⑳ 的口径）：
  本地五道门禁（`_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc` / `_prefire_check`）
  **全部只抽 `[CORE-BEGIN]..[CORE-END]`**（`tools/radius_hostsim.py:47` 的 `extract_core`），
  而本包改的是 `[CORE-END]` **之外**的 `radius()` 入口 ⇒ 五门对本次改动**零覆盖**。
  ⇒ 本脚本把入口那段解码逻辑**原样**搬到一个 host TU 里，用**包内真头文件** `radius_tiling.h`
  重新钉 ABI，逐位验证 12 个槽位（含 `float r2 / r`）解出来与写进去**逐位相同**。

它证什么 / 不证什么：
  ✔ 证：`RadiusTilingData` = 48 B = 12 × 4 B；12 个 `offsetof` 全对；按 UB 4 B 槽逐字取出的
         12 个 32 bit 值（含 float 位型）**零误差**；小端字节序下 `DataCopyPad(48 B)` 的落点与槽位一一对应。
  ✘ 不证：`DataCopyPad` / `MTE2_S` / `GetValue` 的真机时序与合法性（本机无 NPU，见 §7）。
        那三条的依据是**同平台真实提交物**（GDUT `safety_belt_violation_geometry.cpp:199-223`、
        pinv `pinv_compact.h:24`），本脚本只负责把"槽位对得上"这一半钉死。

用法：python -X utf8 -B build\\v1923_dmatiling\\test_tiling_decode.py
判据：`RESULT: PASS`（12 x 5 用例 + 越界毒化用例 全部逐位一致）。
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1923-dma-tiling')
KERNEL = os.path.join(PKG, 'op_kernel', 'radius.cpp')
TILHDR = os.path.join(PKG, 'op_kernel', 'radius_tiling.h')
CPP = os.path.join(HERE, '_decode_test.cpp')
EXE = os.path.join(HERE, '_decode_test.exe')
GXX = r'C:\mingw64\bin\g++.exe'

FIELDS = ['n', 'm', 'd', 'k', 'bx', 'by', 'isFp16', 'ignoreSame',
          'r2', 'r', 'spin', 'qblk']


# ---------------------------------------------------------------- 一、源码级契约
def check_kernel_source():
    src = io.open(KERNEL, encoding='utf-8').read()
    need = [
        'REGISTER_TILING_DEFAULT(RadiusTilingData);',
        'cpTil.blockLen   = (uint32_t)sizeof(RadiusTilingData);',
        'DataCopyPad(tilUb, tilGm, cpTil, padTil);',
        'SetFlag<HardEvent::MTE2_S>(0);',
        'WaitFlag<HardEvent::MTE2_S>(0);',
        'tilUb.GetValue(11u)',
        'static_assert(sizeof(RadiusTilingData) == 48u',
    ]
    bad = []
    for s in need:
        if s not in src:
            bad.append('缺 %s' % s)
    # 注释里提到旧宏是允许的（本包注释就是在讲"替掉它"）；**代码行**里必须一条都没有
    code_only = '\n'.join(l.split('//')[0] for l in src.split('\n'))
    if 'GET_TILING_DATA' in code_only:
        bad.append('代码里仍有 GET_TILING_DATA*（本包必须删净）')
    # 入口段（从 REGISTER_TILING_DEFAULT 起）禁止任何 unsigned<->浮点 强转（AGENTS §4 第 7 条）
    tail = src.split('REGISTER_TILING_DEFAULT(RadiusTilingData);', 1)[1]
    for tok in ('(float)(', '(double)(', 'static_cast<float>('):
        if tok in tail:
            bad.append('入口段出现 %s ⇒ 触碰 AICore 禁用的 unsigned<->浮点 强转' % tok)
    if b'\r\n' in io.open(KERNEL, 'rb').read():
        bad.append('radius.cpp 含 CRLF')
    if io.open(TILHDR, 'rb').read().count(b'\r\n'):
        bad.append('radius_tiling.h 含 CRLF')
    if len(FIELDS) != 12:
        bad.append('FIELDS 不是 12 个')
    return bad


# ---------------------------------------------------------------- 二、生成 host TU
CPP_TMPL = r'''// 自动生成（build/v1923_dmatiling/test_tiling_decode.py），勿手改。
// 用**包内真头文件**钉 ABI，并把 radius.cpp 入口那 12 行 GetValue 解码逐句搬过来。
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <cstdio>
#include "__HDR__"

// ---- ABI 断言：与 radius.cpp 入口里的 static_assert 同一套（编译通过 = 槽位钉死）----
static_assert(sizeof(RadiusTilingData) == 48u, "ABI: 必须是 12 x 4 B");
static_assert(offsetof(RadiusTilingData, n) == 0u,  "slot0  n");
static_assert(offsetof(RadiusTilingData, m) == 4u,  "slot1  m");
static_assert(offsetof(RadiusTilingData, d) == 8u,  "slot2  d");
static_assert(offsetof(RadiusTilingData, k) == 12u, "slot3  k");
static_assert(offsetof(RadiusTilingData, bx) == 16u, "slot4  bx");
static_assert(offsetof(RadiusTilingData, by) == 20u, "slot5  by");
static_assert(offsetof(RadiusTilingData, isFp16) == 24u, "slot6  isFp16");
static_assert(offsetof(RadiusTilingData, ignoreSame) == 28u, "slot7  ignoreSame");
static_assert(offsetof(RadiusTilingData, r2) == 32u, "slot8  r2(float)");
static_assert(offsetof(RadiusTilingData, r) == 36u,  "slot9  r(float)");
static_assert(offsetof(RadiusTilingData, spin) == 40u, "slot10 spin");
static_assert(offsetof(RadiusTilingData, qblk) == 44u, "slot11 qblk");
static_assert(offsetof(RadiusTilingData, qblk) + 4u == sizeof(RadiusTilingData), "尾部无 padding");

// ---- 伪 UB：64 B，与 kernel 里 LocalTensor<uint32_t>(VECCALC, 0u, 16u) 同形 ----
namespace {
constexpr uint32_t kSlots = 12u;            // 真实字段数
constexpr uint32_t kUbSlots = 16u;          // kernel 侧给的 64 B（DataCopyPad 只写前 48 B）
static_assert(kSlots * 4u == sizeof(RadiusTilingData), "12 槽 <=> 48 B");

struct FakeUb { alignas(64) unsigned char b[64]; };

// PutU32 == 真机 DataCopyPad 往 UB 落 4 B（小端、4 B 槽）；用 memcpy 避免别名 UB
void PutU32(FakeUb &u, uint32_t idx, uint32_t v) {
    std::memcpy(u.b + idx * 4u, &v, 4u);
}
// GetU32 == LocalTensor<uint32_t>::GetValue(idx) 的 host 等价物
uint32_t GetU32(const FakeUb &u, uint32_t idx) {
    uint32_t v;
    std::memcpy(&v, u.b + idx * 4u, 4u);
    return v;
}
uint32_t BitsOf(float f) { uint32_t v; std::memcpy(&v, &f, 4u); return v; }

// ---- 与 radius.cpp 入口**逐句同构**的解码（只把 GetValue 换成 GetU32）----
RadiusTilingData Decode(const FakeUb &tilUb) {
    RadiusTilingData t;
    t.n          = GetU32(tilUb, 0u);
    t.m          = GetU32(tilUb, 1u);
    t.d          = GetU32(tilUb, 2u);
    t.k          = GetU32(tilUb, 3u);
    t.bx         = GetU32(tilUb, 4u);
    t.by         = GetU32(tilUb, 5u);
    t.isFp16     = GetU32(tilUb, 6u);
    t.ignoreSame = GetU32(tilUb, 7u);
    union { uint32_t u; float f; } cvR2;
    cvR2.u = GetU32(tilUb, 8u);
    t.r2 = cvR2.f;
    union { uint32_t u; float f; } cvR;
    cvR.u = GetU32(tilUb, 9u);
    t.r = cvR.f;
    t.spin       = GetU32(tilUb, 10u);
    t.qblk       = GetU32(tilUb, 11u);
    return t;
}

const char *kName[12] = {"n", "m", "d", "k", "bx", "by", "isFp16", "ignoreSame",
                         "r2", "r", "spin", "qblk"};

int g_fail = 0;
int g_cases = 0;

// w[0..11] = 期望的 12 个 32 bit 字（float 按**位型**给，不按数值给）
// poison: 把 UB 的 [poisonFrom, 16) 槽写成 poisonVal —— 用来证明解码**不越读 48 B**
void RunCase(const char *tag, const uint32_t w[12], uint32_t poisonFrom, uint32_t poisonVal) {
    ++g_cases;
    FakeUb ub;
    std::memset(ub.b, 0xAA, sizeof(ub.b));          // 整块先毒化
    for (uint32_t i = 0; i < kSlots; ++i) { PutU32(ub, i, w[i]); }
    for (uint32_t i = poisonFrom; i < kUbSlots; ++i) { PutU32(ub, i, poisonVal); }

    RadiusTilingData t = Decode(ub);
    uint32_t got[12];
    got[0] = t.n; got[1] = t.m; got[2] = t.d; got[3] = t.k;
    got[4] = t.bx; got[5] = t.by; got[6] = t.isFp16; got[7] = t.ignoreSame;
    got[8] = BitsOf(t.r2); got[9] = BitsOf(t.r);
    got[10] = t.spin; got[11] = t.qblk;

    int bad = 0;
    for (uint32_t i = 0; i < kSlots; ++i) {
        if (got[i] != w[i]) {
            if (!bad) { std::printf("  [FAIL] %s\n", tag); }
            std::printf("         slot%02u %-10s got=0x%08X exp=0x%08X\n",
                        i, kName[i], got[i], w[i]);
            ++bad;
        }
    }
    if (bad) { g_fail += bad; }
    else { std::printf("  [ OK ] %-26s 12/12 逐位一致（含 float 位型 r2=0x%08X r=0x%08X）\n",
                       tag, got[8], got[9]); }
}

// 交叉核对：float 槽按**数值**也要能还原（部分是精确可表示常量）
void RunFloatValueCase(const char *tag, uint32_t wN, uint32_t wM, uint32_t wD, uint32_t wK,
                       uint32_t wBx, uint32_t wBy, uint32_t wF16, uint32_t wIgn,
                       float r2, float r, uint32_t wSpin, uint32_t wQblk) {
    uint32_t w[12];
    std::memcpy(&w[8], &r2, 4u);
    std::memcpy(&w[9], &r, 4u);
    w[0] = wN; w[1] = wM; w[2] = wD; w[3] = wK; w[4] = wBx; w[5] = wBy;
    w[6] = wF16; w[7] = wIgn; w[10] = wSpin; w[11] = wQblk;
    RunCase(tag, w, kSlots, 0xAAAAAAAAu);

    FakeUb ub;
    std::memset(ub.b, 0, sizeof(ub.b));
    for (uint32_t i = 0; i < kSlots; ++i) { PutU32(ub, i, w[i]); }
    RadiusTilingData t = Decode(ub);
    if (!(t.r2 == r2) || !(t.r == r)) {           // 数值相等（不是位型）
        std::printf("  [FAIL] %s: 数值还原 r2=%g(exp %g) r=%g(exp %g)\n", tag,
                    (double)t.r2, (double)r2, (double)t.r, (double)r);
        ++g_fail;
    }
}
}  // namespace

int main() {
    std::printf("[v1923] RadiusTilingData host 解码测试（sizeof=%u B，12 槽）\n",
                (unsigned)sizeof(RadiusTilingData));

    {
        const uint32_t w[12] = {20000u, 75u, 2u, 32u, 1u, 1u, 0u, 0u,
                                0x40800000u, 0x40000000u, 0u, 0u};   // r2 = 4.0f, r = 2.0f
        RunCase("typical-c1-like", w, kSlots, 0xAAAAAAAAu);
    }
    {
        const uint32_t w[12] = {0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu, 1u,
                                0xFFFFFFFEu, 0xDEADBEEFu, 0xFFFFFFFFu, 0u,
                                0x00000001u, 0x7FC00000u, 0x7F800000u, 0x80000001u};
        RunCase("u32-extremes+float-bits", w, kSlots, 0xAAAAAAAAu);
    }
    {
        const uint32_t w[12] = {0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u,
                                0u, 0u, 0u, 0u};
        RunCase("all-zero", w, kSlots, 0xAAAAAAAAu);
    }
    {
        const uint32_t w[12] = {61440u, 5100u, 3u, 64u, 8u, 4u, 1u, 1u,
                                0xFFC00000u, 0x80000000u, 123456u, 8u};  // -NaN, -0.0f
        RunCase("neg-nan/neg-zero", w, kSlots, 0xAAAAAAAAu);
    }
    {
        // 硬编码 48 B 小端字节流（Python 侧 struct.pack 生成）：证明**字节序 <=> 槽位**一一对应
        FakeUb ub;
        const unsigned char blob[48] = { __BLOB__ };
        std::memcpy(ub.b, blob, 48u);
        for (uint32_t i = 12u; i < kUbSlots; ++i) { PutU32(ub, i, 0xAAu); }  // 尾部毒化
        RadiusTilingData t = Decode(ub);
        const uint32_t exp[12] = { __BLOB_EXP__ };
        const uint32_t got[12] = {t.n, t.m, t.d, t.k, t.bx, t.by, t.isFp16, t.ignoreSame,
                                  BitsOf(t.r2), BitsOf(t.r), t.spin, t.qblk};
        ++g_cases;
        int bad = 0;
        for (uint32_t i = 0; i < 12u; ++i) {
            if (got[i] != exp[i]) {
                if (!bad) { std::printf("  [FAIL] hardcoded-blob-LE\n"); }
                std::printf("         slot%02u %-10s got=0x%08X exp=0x%08X\n",
                            i, kName[i], got[i], exp[i]);
                ++bad;
            }
        }
        if (!bad) { std::printf("  [ OK ] %-26s 48 B 字节流 -> 12 槽逐位一致\n", "hardcoded-blob-LE"); }
        else { g_fail += bad; }
    }
    {
        // 越读防线：只把 0..11 写对，48..63 全毒成 0xAA；解码必须一丝不变
        const uint32_t w[12] = {16384u, 6144u, 2u, 128u, 3u, 2u, 0u, 1u,
                                0x40A00000u, 0x40400000u, 7u, 1u};
        RunCase("poison-after-48B", w, kSlots, 0xAAAAAAAAu);
    }

    RunFloatValueCase("float-exact-values", 24576u, 6000u, 2u, 8u, 1u, 1u, 0u, 0u,
                      6.25f, 2.5f, 0u, 0u);
    RunFloatValueCase("float-r-le-0", 8192u, 20u, 3u, 16u, 0u, 0u, 0u, 0u,
                      1.0f, -1.0f, 0u, 0u);

    std::printf("\n用例 %d 条，失败 %d 处\n", g_cases, g_fail);
    std::printf("RESULT: %s\n", g_fail ? "FAIL" : "PASS");
    return g_fail ? 1 : 0;
}
'''


def build_tu():
    hdr = TILHDR.replace('\\', '/')
    # 硬编码小端字节流（12 x uint32）+ 同一份期望值
    blob_words = [0x12345678, 0x00000002, 0xABCDEF01, 0x00000040,
                  0x00000008, 0x00000004, 0x00000001, 0x00000000,
                  0x40C00000, 0x40400000, 0x00000009, 0x00000003]
    blob = b''.join(w.to_bytes(4, 'little') for w in blob_words)
    assert len(blob) == 48
    blob_txt = ', '.join('0x%02Xu' % c for c in blob)
    exp_txt = ', '.join('0x%08Xu' % w for w in blob_words)
    src = (CPP_TMPL
           .replace('__HDR__', hdr)
           .replace('__BLOB__', blob_txt)
           .replace('__BLOB_EXP__', exp_txt))
    io.open(CPP, 'w', encoding='utf-8', newline='\n').write(src)
    assert b'\r\n' not in io.open(CPP, 'rb').read()
    return blob_words


def main():
    print('[1/3] 源码级契约检查：%s' % KERNEL)
    bad = check_kernel_source()
    if bad:
        for b in bad:
            print('  [ERR] ' + b)
        print('RESULT: FAIL')
        return 1
    print('  [ OK ] 7 条必需形态齐全；GET_TILING_DATA_WITH_STRUCT 已删净；入口段零 unsigned<->float 强转；LF-only')

    print('[2/3] 生成 host TU 并用 g++ 实编：%s' % CPP)
    if not os.path.isfile(GXX):
        print('  [ERR] 找不到 %s' % GXX)
        print('RESULT: FAIL')
        return 1
    blob_words = build_tu()
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-Wall', '-Wextra',
                        '-o', EXE, CPP],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        print('RESULT: FAIL（编译失败 ⇒ static_assert / 解码逻辑 不过）')
        return 1
    warn = (p.stderr or '').strip()
    if warn:
        print('  [warn] ' + warn.replace('\n', '\n         '))

    print('[3/3] 运行（12 槽 x 8 用例 + 48 B 硬编码字节流）')
    r = subprocess.run([EXE], capture_output=True, text=True, encoding='utf-8', errors='replace')
    sys.stdout.write(r.stdout or '')
    if r.returncode != 0:
        sys.stderr.write(r.stderr or '')
        print('RESULT: FAIL')
        return 1
    print('硬编码 blob 的 12 个字（小端写入、按槽读出）：')
    print('  ' + ', '.join('0x%08X' % w for w in blob_words))
    print('RESULT: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
