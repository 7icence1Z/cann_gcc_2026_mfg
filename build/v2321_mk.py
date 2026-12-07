# -*- coding: utf-8 -*-
"""v2321 = v2320-c3stream-sega + 【c4 专属】网格自适应档（把 v2118 给 fp16 打的补丁补到 fp32-D=2 档）。

靶心（源码 L4282-4294 / NOTES.md §③）：
  c4 的网格恒为 `Gs=32 / C=1024`（`ci0=0` 写死），每格 ~24 点 ⇒ `real < 64` ⇒ `spOK=false`
  ⇒ 批量 `GatherMask` + 整池排序快路**恒不触发** ⇒ 每条查询都付"逐查询固定开销"。
  源码 L4272-4281 的注释自己写着这条机制，但当年只给 `f16s`（fp16/D=2 = c3）打了补丁。

本包只把那个 `if (f16s && ...)` 放宽到 `f16s || (DD==2 && !FP16 && !kW && !haloG)`（= c4 档）。
语义不变（池仍是 3×3 邻域，多余点被码号筛掉）；容量闸/40 核一致性沿用既有三态搜索。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2320-c3stream-sega')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2321-c4-gspolicy')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
k = rd(KP)

OLD = """            int32_t ci0 = 0;
            if (f16s && kk > 0 && n > 0) {"""
NEW = """            // ===== [v2321 · 唯一变量] c4（`DD==2 ∧ !FP16 ∧ !kW ∧ !haloG`）也走 `Gs ≈ sqrt(n/k)` 自适应档 =====
            //   旧行为：`ci0 = 0` 写死 ⇒ 恒从 `Gs=32 / C=1024` 起搜 ⇒ c4 每格 ~24 点 ⇒ `real < 64`
            //   ⇒ `spOK=false`、整池排序/批量压实快路**恒不触发**（本地 `bn=40` 计数器实证：sort32=0 mrg=0 spOK=0）。
            //   本式让 c4 也按 `sqrt(n/k)` 取档（`Gs=16 / C=256` ⇒ 每格 ~96 点、每格 ~100 查询 ⇒ `spOK` 打开），
            //   逐查询固定开销被整池摊薄。语义不变：池仍是 3×3 邻域，多余点被码号筛掉；判据只读 `n/m/k` ⇒ 40 核一致。
            const bool gAdapt = f16s || ((DD == 2) && !FP16 && !kW && !haloG);
            int32_t ci0 = 0;
            if (gAdapt && kk > 0 && n > 0) {"""
assert k.count(OLD) == 1, k.count(OLD)
k = k.replace(OLD, NEW, 1)
wr(KP, k)

k = rd(KP)
assert k.count('const bool gAdapt') == 1
assert k.count('RadiusC3Stream') == 2 and 'RadiusFlatIdx2' not in k
total = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    bb = open(os.path.join(DST, rel), 'rb').read()
    total += len(bb)
    print('%-26s %7d B  crlf=%d bom=%d' % (rel, len(bb), bb.count(b'\r\n'), 1 if bb[:3] == b'\xef\xbb\xbf' else 0))
print('4 files total = %d B  (cap 386000 / red 390000)' % total)
assert total < 386000, total
print('OK')
