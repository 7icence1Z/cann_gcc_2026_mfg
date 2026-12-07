# -*- coding: utf-8 -*-
"""原语级最小用例：half 版 `CompareScalar` / `GatherMask` / half 算术（`+`/`*` 的 RNE）。

为什么单独写这一支（而不是只跑整内核）：
  AGENTS §9 ⑳ 的教训是「七门全绿但机制没跑」。整内核用例只能证明"最终输出对"，
  一旦 half 比较的**掩码位序**或 `GatherMask` 的 **maskCount 截断**是错的，
  输出也可能因为掩码范围恰好不跨越错误位而碰巧对。所以先在这三个原语上做**逐位**对拍：
    C1  half `CompareScalar`，al = 128 与 256（覆盖 256 B 对齐的两种长度）
    C2  `GatherMask(maskCount = nvu < al)`：验证 `>= nvu` 的掩码位一律不读（v940 L1299 的依赖）
    C3  half `operator+` / `operator*`：4096 组随机位型，要求与 numpy float16 **逐位**相同
        （这条是"一次运算 = 精确结果 + 一次 RNE"的直接证据；主链 c3 的 d2 全靠它）

基准 = numpy 的 float16（独立实现，不是我这套 C++ 的翻译）。
用法： python -B build\\cb01\\halfw\\prim_h166.py
"""
import io
import os
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import importlib.util                                                   # noqa: E402

_spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_prim')
os.makedirs(OUTD, exist_ok=True)
GXX = ab.GXX

# ---------- 固定输入表（C++ 侧从同一个 list 生成，两侧共用同一批位型）----------
FIXED = [
    0x0000,  # +0
    0x8000,  # -0
    0x3C00,  # 1.0            == r2w ⇒ 命中（LE）
    0x3C04,  # 1.0078125      == 1+16u ⇒ 命中
    0x3C05,  # 1.0097656      >  r2w ⇒ 不命中
    0x3BFF,  # 0.99951        <  ⇒ 命中
    0xBC00,  # -1.0           <  ⇒ 命中
    0x4000,  # 2.0            >  ⇒ 不命中
    0xFBFF,  # -65504         <  ⇒ 命中
    0x7BFF,  # 65504  (= 本包的 farH 毒值) > ⇒ 不命中
    0x7C00,  # +inf           >  ⇒ 不命中
    0xFC00,  # -inf           <  ⇒ 命中
    0x7E00,  # NaN            ⇒ 一律不命中
    0x7FFF,  # NaN(qNaN)      ⇒ 一律不命中
    0xFE00,  # -NaN           ⇒ 一律不命中
    0x0001,  # +subnormal 最小值 < ⇒ 命中
    0x03FF,  # +subnormal 最大   < ⇒ 命中
    0x8001,  # -subnormal 最小   < ⇒ 命中
]
LCG = 12345


def nextbits():
    global LCG
    LCG = (LCG * 1103515245 + 12345) & 0xFFFFFFFF
    return (LCG >> 8) & 0xFFFF


VB = FIXED + [nextbits() for _ in range(256 - len(FIXED))]        # 256 lane
PAIRS = [(nextbits(), nextbits()) for _ in range(4096)]           # half 算术对拍
R2W = 0x3C00                                                      # 1.0

# ---------- numpy 侧的期望 ----------
def f16(bits):
    return np.array([bits], dtype=np.uint16).view(np.float16)[0]


def bits_of(a):
    return int(np.array([a], dtype=np.float16).view(np.uint16)[0])


with np.errstate(all='ignore'):
    sc = f16(R2W)
    exp_hit = []
    for b in VB:
        v = f16(b)
        exp_hit.append(bool(v <= sc))          # NaN 比较恒 False（numpy 同 IEEE）
    exp_add = []
    exp_mul = []
    for (x, y) in PAIRS:
        with np.errstate(all='ignore'):
            exp_add.append(bits_of(np.float16(f16(x) + f16(y))))
            exp_mul.append(bits_of(np.float16(f16(x) * f16(y))))


def mask_words(hit, cout):
    w = [0] * ((cout + 31) // 32)
    for i in range(cout):
        if hit[i]:
            w[i >> 5] |= 1 << (i & 31)          # LSB-first（v653 判题确认）
    return ''.join('%08x' % x for x in w)


# ---------- 生成 TU ----------
def gen_tu():
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF]
    parts.append(io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'),
                         encoding='utf-8').read())
    parts.append(io.open(os.path.join(HERE, 'shim_h166.h'), encoding='utf-8').read())
    parts.append('using namespace AscendC;')
    parts.append('static const uint16_t V[256] = {%s};' % ','.join('0x%04X' % b for b in VB))
    parts.append('static const uint16_t PA[4096][2] = {%s};'
                 % ','.join('{0x%04X,0x%04X}' % p for p in PAIRS))
    parts.append(r'''
static void dump_mask(const char *tag, const LocalTensor<uint8_t> &mk, uint32_t words) {
    const uint32_t *w = reinterpret_cast<const uint32_t *>(mk.p);
    fprintf(stderr, "[PRIM] mask %s=", tag);
    for (uint32_t i = 0; i < words; ++i) { fprintf(stderr, "%08x", w[i]); }
    fprintf(stderr, "\n");
}
int main() {
    LocalTensor<half>     h  (TPosition::VECCALC, 0u,     256u);
    LocalTensor<uint8_t>  mk (TPosition::VECCALC, 8192u,  64u);
    LocalTensor<uint32_t> mkw(TPosition::VECCALC, 8192u,  16u);   // 同一块内存的 u32 视图
    LocalTensor<int32_t>  ix (TPosition::VECCALC, 12288u, 256u);
    LocalTensor<int32_t>  sel(TPosition::VECCALC, 16384u, 256u);
    for (uint32_t i = 0; i < 256u; ++i) {
        half x; x.bits = V[i];
        h.SetValue(i, x);
        ix.SetValue(i, (int32_t)i);
    }
    half r2w; r2w.bits = 0x3C00u;
    // ---- C1：half CompareScalar，al = 128 / 256 ----
    const uint32_t ALS[2] = {128u, 256u};
    char tag[64];
    for (int k = 0; k < 2; ++k) {
        const uint32_t al = ALS[k];
        CompareScalar(mk, h, r2w, CMPMODE::LE, al);
        snprintf(tag, sizeof(tag), "al%u", al);
        dump_mask(tag, mk, al / 32u);
        // ---- C2：GatherMask，maskCount = nvu < al ⇒ 高位掩码不许被读 ----
        const uint32_t NV[3] = {al, 120u, 100u};
        for (int j = 0; j < 3; ++j) {
            const uint32_t nvu = (NV[j] > al) ? al : NV[j];
            CompareScalar(mk, h, r2w, CMPMODE::LE, al);      // 掩码按 al 生成
            uint64_t cnt = 0;
            GatherMask(sel, ix, mkw, true, nvu, GatherMaskParams{1, 1, 0, 0}, cnt);
            fprintf(stderr, "[PRIM] sel al%u nvu%u cnt%llu =", al, nvu, (unsigned long long)cnt);
            for (uint64_t t = 0; t < cnt; ++t) { fprintf(stderr, " %d", (int)sel.GetValue((uint32_t)t)); }
            fprintf(stderr, "\n");
        }
    }
    // ---- C3：half 算术（精确 + 单次 RNE）----
    fprintf(stderr, "[PRIM] add =");
    for (int i = 0; i < 4096; ++i) {
        half x; x.bits = PA[i][0];
        half y; y.bits = PA[i][1];
        half z = x + y;
        fprintf(stderr, "%04x", (unsigned)z.bits);
    }
    fprintf(stderr, "\n[PRIM] mul =");
    for (int i = 0; i < 4096; ++i) {
        half x; x.bits = PA[i][0];
        half y; y.bits = PA[i][1];
        half z = x * y;
        fprintf(stderr, "%04x", (unsigned)z.bits);
    }
    fprintf(stderr, "\n");
    return 0;
}
''')
    tu = os.path.join(OUTD, '_tu_prim.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_prim.exe')
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('原语用例编译失败')
    return exe


def main():
    exe = gen_tu()
    p = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = p.stderr or ''
    if p.returncode != 0:
        sys.stderr.write(err)
        raise SystemExit('原语用例运行失败 rc=%d' % p.returncode)
    got = {}
    for ln in err.split('\n'):
        if not ln.startswith('[PRIM] '):
            continue
        body = ln[7:]
        if body.startswith('mask '):
            k, v = body[5:].split('=', 1)
            got['mask:' + k] = v
        elif body.startswith('sel '):
            head, tail = body[4:].split('=', 1)
            got['sel:' + head.strip()] = tail.split()
        elif body.startswith('add '):
            got['add'] = body.split('=', 1)[1].strip()
        elif body.startswith('mul '):
            got['mul'] = body.split('=', 1)[1].strip()

    bad = 0
    print('== 原语级最小用例（对拍基准 = numpy float16）==')
    for al in (128, 256):
        exp = mask_words(exp_hit[:al], al)
        have = got.get('mask:al%d' % al, '')
        ok = (exp == have)
        print('  C1 mask al=%-3d %s' % (al, 'OK' if ok else 'DIFF exp=%s got=%s' % (exp, have)))
        bad += 0 if ok else 1
        for nvu in (al, 120, 100):
            if nvu > al:
                continue
            # 期望：按前 nvu 位压缩
            idx = [i for i in range(nvu) if exp_hit[i]]
            exp_sel = [str(i) for i in idx]
            have_sel = got.get('sel:al%d nvu%d cnt%d' % (al, nvu, len(idx)), got.get('sel:al%d nvu%d' % (al, nvu), None))
            # 键里带 cnt ⇒ 先找出实际那一条
            key = [k for k in got if k.startswith('sel:al%d nvu%d ' % (al, nvu))]
            have_cnt = None
            if key:
                have_sel = got[key[0]]
                have_cnt = int(key[0].rsplit('cnt', 1)[1])
            ok = (have_sel == exp_sel) and (have_cnt == len(idx))
            print('  C2 GatherMask al=%-3d nvu=%-3d 期望命中=%-4d %s'
                  % (al, nvu, len(idx), 'OK' if ok else
                     'DIFF cnt=%s exp=%d' % (have_cnt, len(idx))))
            bad += 0 if ok else 1

    def is_nan(b):
        return ((b >> 10) & 0x1F) == 31 and (b & 0x3FF) != 0

    def check_op(tag, exp_list, have_str):
        """NaN 感知的逐位对拍。

        ⚠️ NaN 的**载荷**（sign/quiet/尾数）IEEE 754 不规定：numpy 传播操作数载荷（如 `0xFFF1`），
        而我的实现吃的是 x86 的 `inf-inf`/`0*inf` 默认 NaN（`0xFE00`）。两者**都是 NaN**。
        对本内核无影响：`d2` 出现 NaN ⇒ `CompareScalar(LE)` 在两个臂里都判"不命中"（IEEE 与官方 Compares
        语义一致）⇒ 判定与输出逐字节相同。所以这里只要求「NaN 对 NaN、非 NaN 逐位相等」，
        并把"NaN 载荷不同"单独计数，标 `[UNVERIFIED]`（真机 NaN 载荷未知，也无从影响结果）。
        """
        n = len(exp_list)
        if len(have_str) != 4 * n:
            return False, n, 0, [('长度不符', len(have_str), 4 * n)]
        bads = []
        pay = 0
        for i in range(n):
            hb = int(have_str[4 * i:4 * i + 4], 16)
            eb = exp_list[i]
            if is_nan(eb):
                if not is_nan(hb):
                    bads.append((PAIRS[i], '%04x' % hb, '%04x' % eb))
                elif hb != eb:
                    pay += 1
            elif hb != eb:
                bads.append((PAIRS[i], '%04x' % hb, '%04x' % eb))
        ok = not bads
        print('  C3 half `%s`  %d 组（非 NaN 逐位 + NaN 对 NaN）%s%s'
              % (tag, n, 'OK' if ok else 'DIFF',
                 '' if pay == 0 else '   [NaN 载荷不同 %d 组，不影响判定]' % pay))
        for t in bads[:5]:
            print('     前 5 处：(0x%04X,0x%04X) got=%s exp=%s'
                  % (t[0][0], t[0][1], t[1], t[2]))
        return ok, n, pay, bads

    ok, _n, _p, _b = check_op('+', exp_add, got.get('add', ''))
    bad += 0 if ok else 1
    ok, _n, _p, _b = check_op('*', exp_mul, got.get('mul', ''))
    bad += 0 if ok else 1
    print('\nRESULT: %s  (%d 处不一致)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


sys.exit(main())
