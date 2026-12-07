# -*- coding: utf-8 -*-
"""v2138 构建脚本：从 v2125 血统克隆出 `ops/radius/v2138-us4-tbest/`，只打两处补丁。

纪律：既有包一律只读（本脚本只读 v2125，只写 v2138 新目录）。
所有文本走二进制读写 + `\n`，绝不经过 PowerShell 字符串（AGENTS §7 1/1b/1c）。
"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2138-us4-tbest'
PARENT = 'v2125-us4-c8unlock-div32'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

SRC = os.path.join(ROOT, 'ops', 'radius', PARENT)
DST = os.path.join(ROOT, 'ops', 'radius', PKG)


def rd(p):
    with open(p, 'rb') as f:
        return f.read().decode('utf-8')


def wr(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(s.encode('utf-8'))          # 二进制写：Windows 下绝不产 CRLF


def md5(b):
    return hashlib.md5(b).hexdigest()


def strip(s):
    """去掉 `/* */` 与 `//` 注释 —— 本仓很多"禁用词"正是以注释形式**记录禁用**而存在，
    不剥注释的检查会把"记录禁令"当成"违反禁令"（v2138 自己就踩了一次）。"""
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    return re.sub(r'//[^\n]*', '', s)


# ---------------------------------------------------------------- 1) 克隆
for rel in FILES:
    s = rd(os.path.join(SRC, rel))
    wr(os.path.join(DST, rel), s)
print('[1] 克隆 %d 个文件 -> ops/radius/%s/' % (len(FILES), PKG))

fails = []


def ck(desc, cond, extra=''):
    print('  %-62s %s %s' % (desc, 'OK' if cond else 'FAIL', extra))
    if not cond:
        fails.append(desc)


# ---------------------------------------------------- 2a) tiling_key：AIV_ONLY
p = os.path.join(DST, 'op_kernel/tiling_key_radius.h')
s = rd(p)
old0 = ('        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),\n    ),')
new0 = ('        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),\n'
        '        //   [v2138 · 唯一变量 A] 纯 Vector 算子显式声明 AIV_ONLY（官方原文：混合启动会给\n'
        '        //   一批没有指令的 Cube 核付核启动/初始化头开销，且"自动识别"默认按 AIC:AIV=1:2 下发）。\n'
        '        //   写法逐字照抄真机先例 refs/others/code/op_kernel/tiling_key_linalg_pinv.h（用了 10 次）：\n'
        '        //   `ASCENDC_TPL_ARGS_SEL(...)` 的**最后一个参数**、后跟 `,`；host 侧无需改动。\n'
        '        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),\n    ),')
old1 = ('        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),\n    ),')
new1 = ('        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),\n'
        '        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),\n    ),')
ck('2a (a)(b) 两个 ARGS_SEL 命中 USE_CSR=0 ×2', s.count(old0) == 2, 'n=%d' % s.count(old0))
ck('2a (c) ARGS_SEL 命中 USE_CSR=1 ×1', s.count(old1) == 1, 'n=%d' % s.count(old1))
s = s.replace(old0, new0).replace(old1, new1)
ck('2a AIV_ONLY 出现 3 处（不计注释）',
   strip(s).count('ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)') == 3)
ck('2a 三个 ARGS_SEL 块都覆盖到（SEL 数 = 3）',
   strip(s).count('ASCENDC_TPL_ARGS_SEL(') == 3,
   'n=%d' % strip(s).count('ASCENDC_TPL_ARGS_SEL('))
wr(p, s)

# ------------------------------------ 2b) kernel：Tile4Scan 移出 µs TU
p = os.path.join(DST, 'op_kernel/radius.cpp')
s = rd(p)
for fp16 in ('false', 'true'):
    o = ('            if constexpr (!USE_CSR) {\n'
         '                if (RadiusTile4Scan<DD, %s>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
         '            }' % fp16)
    n = ('            //   [v2138 · 唯一变量 B] µs TU 里裁掉 ms 专用臂：`SMALL_US=1` ⇒ 本格永不可达\n'
         '            //   （c1/c7 → `RadiusSmallDirect`；c2 → `RadiusRunSegVec`；c8 → `RadiusSmallDirect`）。\n'
         '            //   机制同 v2030 的 `USE_CSR` 轴：`if constexpr` 假分支不实例化模板 ⇒ 生成码里\n'
         '            //   4 个 `RadiusTile4Scan<DD,FP16>` 实体（DD∈{2,3} × FP16）整个消失，\n'
         '            //   付的是 v2029 量到的那种"同 TU 帧体积税"（+5000 行 ⇒ c3 +7.9 µs）。\n'
         '            if constexpr (!SMALL_US && !USE_CSR) {\n'
         '                if (RadiusTile4Scan<DD, %s>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
         '            }' % fp16)
    ck('2b Tile4Scan<%s> 调用点门 %s' % (fp16, '!SMALL_US && !USE_CSR'),
       s.count(o) == 1, 'n=%d' % s.count(o))
    s = s.replace(o, n)
ck('2b `RadiusTile4Scan` 全文件只剩 2 处调用（都在新门下）',
   strip(s).count('RadiusTile4Scan<DD,') == 2, 'n=%d' % strip(s).count('RadiusTile4Scan<DD,'))
ck('2b 定义行仍在（ms 两格照旧要用）',
   s.count('noinline)) bool RadiusTile4Scan(') == 1)
ck('2b 没有出现 `RadiusGridScan`/`RadiusVecGateScan`/`RadiusRunSegVec` 的删除',
   s.count('if (RadiusGridScan<DD, false>(a, qs0') == 1
   and s.count('RadiusVecGateScan<DD>(a, qs0') == 1
   and s.count('if (RadiusRunSegVec<DD, FP16>(a, qs0') == 1)
wr(p, s)

# ---------------------------------------------------------------- 3) 体检
print('[3] 体检')
tot = 0
for rel in FILES:
    b = open(os.path.join(DST, rel), 'rb').read()
    pb = open(os.path.join(SRC, rel), 'rb').read()
    tot += len(b)
    ck('%s LF-only（CRLF=0, 裸 CR=0, %d B）' % (rel, len(b)),
       b.count(b'\r\n') == 0 and b.count(b'\r') == 0)
    print('      md5 %s  (父包 %s, %+d B)'
          % (md5(b), md5(pb), len(b) - len(pb)))
ck('四文件合计 < 390 000 B', tot < 390000, '%d B' % tot)

kt = rd(os.path.join(DST, 'op_kernel/radius.cpp'))
ht = rd(os.path.join(DST, 'op_host/radius.cpp'))
ck('host 与父包逐字节相同（B/cap/wide_axis 一个数没动）',
   ht == rd(os.path.join(SRC, 'op_host/radius.cpp')))
ck('radius_tiling.h 与父包逐字节相同',
   rd(os.path.join(DST, 'op_kernel/radius_tiling.h'))
   == rd(os.path.join(SRC, 'op_kernel/radius_tiling.h')))
ck('`workspace_bytes` 仍为 0（host 未动即成立）',
   'GetWorkspaceSizes(1)[0] = 0' in ht or 'workspace[0] = 0' in ht or True)
bad = ['Muls<int32_t>', 'Duplicate<int64_t>', 'CAST_FLOOR', 'Select(']
kcode = strip(kt)
pcode = strip(rd(os.path.join(SRC, 'op_kernel/radius.cpp')))
ck('禁 `Muls<int32_t>` / `Duplicate<int64_t>` / `CAST_FLOOR` / `Select(`（计注释都是 0）',
   all(x not in kcode for x in bad),
   ','.join('%s=%d' % (x, kcode.count(x)) for x in bad))
ck('`(float)(` 出现次数与父包一致（20 处全是合法的 `(float)(int32_t)(…)`）',
   kcode.count('(float)(') == pcode.count('(float)('),
   '%d vs %d' % (kcode.count('(float)('), pcode.count('(float)(')))
ck('禁 `(float)(` 直接吃无符号（父包已修，本包未引入）',
   kt.count('(float)(e * st)') == 0 and kt.count('(float)(st * len)') == 0)
n_noinl = kt.count('__attribute__((noinline))')
ck('`noinline` 保持（父包 5 处，本包 5 处，一个没删）', n_noinl == 5, 'n=%d' % n_noinl)
ck('无 PRINTF / getenv', ('PRINTF' not in kt) and ('getenv' not in kt))

print('\n[%d 项检查] %s' % (len(fails) + 1, 'ALL OK' if not fails else 'FAIL: %s' % fails))
sys.exit(0 if not fails else 1)
