# -*- coding: utf-8 -*-
"""v2124 = v2123 + 入口 tiling 读取形态：48 B `DataCopyPad` ⇒ 64 B 对齐 `DataCopy`。
只有一件变量：`RadiusTilingData` 48→64 B（4 个保留槽）+ 入口改用普通 `DataCopy(...,16u)`。
所有替换断言"恰好命中一次"。"""
import pathlib, shutil, hashlib

ROOT = pathlib.Path('.')
SRC  = ROOT / 'ops/radius/v2123-us4-c2segrot'
DST  = ROOT / 'ops/radius/v2124-us4-fastentry'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
if (DST / 'NOTES.md').exists():
    (DST / 'NOTES.md').unlink()

def rd(p):
    return p.read_text(encoding='utf-8', newline='')

def wr(p, t):
    assert '\r' not in t, 'CRLF 混入: %s' % p
    p.write_text(t, encoding='utf-8', newline='\n')

def sub(path, old, new, tag):
    p = DST / path
    t = rd(p)
    n = t.count(old)
    assert n == 1, '%s: 命中 %d 次（要求 1）' % (tag, n)
    wr(p, t.replace(old, new))
    print('  OK %-10s %s' % (tag, path))

T = 'op_kernel/radius_tiling.h'
K = 'op_kernel/radius.cpp'
H = 'op_host/radius.cpp'

# ---------- T1：结构体 48 → 64 B（只追加不重排） ----------
sub(T,
"""    uint32_t qblk;
};""",
"""    uint32_t qblk;
    // ===== [v2124 · 唯一变量] 4 个保留槽：把结构体凑到 **64 B** =====
    //   入口原来用 `DataCopyPad(tilUb, tilGm, 48 B)` + `DataCopyExtParams`(5 字段) +
    //   `DataCopyPadExtParams`(4 字段) 共 9 条标量初始化；48 B 不是 32 B 的整数倍，所以**只能**
    //   用 Pad 形态。凑到 64 B（= 2 × 32 B）之后就能用普通 `DataCopy`（32 B 粒度）一次搬完，
    //   9 条初始化 + pad 分支全省（≈70 cycle ≈ 0.05 µs / 核，8 格每次都要付）。
    //   ★ 只追加不重排 ⇒ 前 12 个槽位的偏移（0…44）与 v2123 **逐字节一致**（kernel 有 12 条
    //     static_assert 钉住每个偏移）。★ host 会把 4 个槽显式写 0 ⇒ 不存在"读了未初始化 GM"。
    uint32_t rsv0;
    uint32_t rsv1;
    uint32_t rsv2;
    uint32_t rsv3;
};

//   结构体总长就是对内核的 ABI，也是"32 B 粒度 `DataCopy`"的前提 ⇒ 改它必须同步改
//   kernel 入口的 `static_assert(sizeof(...) == 64u)` 与 `DataCopy(..., 16u)`。
static_assert(sizeof(RadiusTilingData) == 64u, "v2124: RadiusTilingData 必须是 16 x 4 B");""",
'T1-hdr64')

# ---------- K1：sizeof 断言 48 → 64 ----------
sub(K,
"""    static_assert(sizeof(RadiusTilingData) == 48u, "v1923: RadiusTilingData 必须是 12 x 4 B");""",
"""    static_assert(sizeof(RadiusTilingData) == 64u, "v2124: RadiusTilingData 必须是 16 x 4 B");""",
'K1-sizeassert')

# ---------- K2：入口 tiling 读取 48 B Pad ⇒ 64 B DataCopy ----------
sub(K,
"""        DataCopyExtParams cpTil;
        cpTil.blockCount = (uint16_t)1u;
        cpTil.blockLen   = (uint32_t)sizeof(RadiusTilingData);   // 字节数（GDUT L208 口径），不是元素数
        cpTil.srcStride  = 0u;
        cpTil.dstStride  = 0u;
        cpTil.rsv        = 0u;
        DataCopyPadExtParams<uint32_t> padTil;
        padTil.isPad = false; padTil.leftPadding = 0u; padTil.rightPadding = 0u; padTil.paddingValue = 0u;
        DataCopyPad(tilUb, tilGm, cpTil, padTil);""",
"""        //   ===== [v2124 · 唯一变量] 48 B `DataCopyPad` ⇒ 64 B 对齐的普通 `DataCopy` =====
        //   ① `RadiusTilingData` 已是 64 B、且 64 = 2 × 32 B ⇒ 普通 `DataCopy` 的 32 B 粒度**合法**
        //      （官方 `GET_TILING_DATA` 搬 tiling 走的就是这条路，见 NOTES.md 的出处）；
        //   ② dst 仍是 `tilUb`（TPosition::VECCALC, 0, 16u）= 64 B ⇒ **UB 布局零位移**
        //      （不把"加字段"的税转嫁给没碰的 shape，AGENTS §5 第 5 条）；
        //   ③ 省掉 `DataCopyExtParams`(5) + `DataCopyPadExtParams`(4) 共 9 条标量初始化
        //      ＋ pad 分支（≈70 cycle ≈ 0.05 µs / 核，8 格每次都付）。
        DataCopy(tilUb, tilGm, 16u);""",
'K2-datacopy')

# ---------- H1：4 个保留槽显式写 0（host 侧，零设备代价） ----------
sub(H,
"""    tiling->qblk = qblk;""",
"""    tiling->qblk = qblk;
    //   ===== [v2124 · 唯一变量] 4 个保留槽显式写 0 =====
    //   结构体已加到 64 B（kernel 入口用 64 B `DataCopy` 一次搬完）。设备侧不读这 4 个槽，
    //   但把它们写 0 ⇒ 被 DMA 搬过去的 64 B 全部是确定值，不存在"读了未初始化 GM"的争议。
    //   host 侧 4 条 store，零设备代价。
    tiling->rsv0 = 0u;
    tiling->rsv1 = 0u;
    tiling->rsv2 = 0u;
    tiling->rsv3 = 0u;""",
'H1-rsv0')

print('\n--- 体检 ---')
tot = 0
for rel in (K, H, T, 'op_kernel/tiling_key_radius.h'):
    p = DST / rel
    b = p.read_bytes()
    tot += len(b)
    print('  %-34s %7d B  CRLF=%d  md5=%s' % (rel, len(b), b.count(b'\r\n'),
          hashlib.md5(b).hexdigest()[:12]))
print('  上传面合计 = %d B (上限 390000)' % tot)
assert all((DST / r).read_bytes().count(b'\r\n') == 0
           for r in (K, H, T, 'op_kernel/tiling_key_radius.h')), 'CRLF 非空'
assert 'DataCopyPad(tilUb' not in rd(DST / K), '旧的 Pad 形态还在'
assert 'DataCopy(tilUb, tilGm, 16u);' in rd(DST / K)
print('OK')
