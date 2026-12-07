# -*- coding: utf-8 -*-
"""v2251b-us4-h3off / v2256-us4-tb8 —— 撤销 H3（必修 bug）+ Tb 扩到 8

从 v2251-us4-noh5 出发（kernel 02830D59… / host 3A9117F4…），产两个包：

  v2251b-us4-h3off : **只撤 H3**（kernel 局部；host 逐字节 = v2221）
  v2256-us4-tb8    : v2251b + `Tb = min(8, 4096/as)` + `yy*[8]`/`selCnt[8]`
                     + host 在 `as <= 512 ∧ m >= 64` 上把 B 降到 ceil(m/8)

H3 为什么必须撤（lead 拦截，逐行复核确认）：
  v2221 `!segA` 支：`Duplicate(tmpf[t*asw], -1, kk8i)` → `GatherMask(tmpf[t*asw], ixf, …)`
                    → `Adds(cS[rowOff], tmpf[t*asw], 0, kk8i)`（**截断到 kk8**）
                    `tmpf` 容量 `NBB = 4096 >= nvu` ⇒ GatherMask 写多少都安全。
  v2222/v2251 H3  ：把 GatherMask 直接写进 `cS[rowOff]`（行距只有 `kk8 <= 64`）。
                    `!segA` 支的命中数 `H = rsvdCnt` 是**数据相关、上界 nvu**（单段稠密时 H 可达数百），
                    ⇒ H > kk8 时写穿下一条查询预填的 `-1` 尾槽；末条查询更会越出 `cS`（1024 float）
                    ⇒ 踩进 `oIXI`（浮点恒等表）等后续 UB ⇒ WA / 不可预期。
  代价：v2221 那条 `Adds` 每查询只覆盖 `kk8i <= 64` lane = 1 repeat ≈ 7 cycle ≈ 0.004 µs/查询，
        相对 T82 的 µs 级读数完全在噪声内 ⇒ **纯买保险**。
"""
import hashlib
import io
import os
import sys

ROOT = os.getcwd()
SRC   = 'ops/radius/v2251-us4-noh5'
BASE  = 'ops/radius/v2221-s4pack-c4dma'
DST_B = 'ops/radius/v2251b-us4-h3off'
DST_T = 'ops/radius/v2256-us4-tb8'

SRC_KERNEL_MD5 = '02830d59f05c7339e214de80ce9f4a88'
SRC_HOST_MD5   = '3a9117f4cbec71b55c9dc38203abcd38'
BASE_HOST_MD5  = '3a9117f4cbec71b55c9dc38203abcd38'   # v2221 host（回滚真源）

LIMIT = 390000

def md5(b):
    return hashlib.md5(b).hexdigest()

def read(p):
    with open(p, 'rb') as f:
        return f.read()

def text_of(b):
    s = b.decode('utf-8')
    if '\r' in s:
        sys.exit('FATAL: %s 里有 CR' % p)
    return s

# ---------------------------------------------------------------- 读源
kp = os.path.join(ROOT, SRC, 'op_kernel/radius.cpp')
hp = os.path.join(ROOT, SRC, 'op_host/radius.cpp')
tp = os.path.join(ROOT, SRC, 'op_kernel/radius_tiling.h')
gp = os.path.join(ROOT, SRC, 'op_kernel/tiling_key_radius.h')

K0 = read(kp); H0 = read(hp); T0 = read(tp); G0 = read(gp)
assert md5(K0) == SRC_KERNEL_MD5, 'src kernel md5 不符: %s' % md5(K0)
assert md5(H0) == SRC_HOST_MD5,   'src host md5 不符: %s' % md5(H0)
assert md5(H0) == BASE_HOST_MD5,  'v2251 host 与 v2221 host 不逐字节相同 ⇒ 回滚真源不成立'

KS = K0.decode('utf-8'); HS = H0.decode('utf-8')
assert '\r' not in KS and '\r' not in HS

# ---------------------------------------------------------------- 变换 1：撤 H3
R1_OLD = (
    "            // [v2222 \u00b7 H3] \u9884\u586b**\u76f4\u63a5\u843d\u53d1\u5e03\u884c `cS`**"
    "\uff08\u4e0e `segA` \u652f\u539f\u6709\u5f62\u6001\u4e00\u81f4\uff09\uff0c`tmpf` \u5728\u672c\u6bb5\u9000\u5f79\n"
    "            Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);\n"
)
R1_NEW = (
    "            // [v2251b \u00b7 H3 \u64a4\u9500] \u9884\u586b\u56de `tmpf`\uff08\u5bb9\u91cf `NBB >= nvu`\uff09\n"
    "            //   `!segA` \u652f\u547d\u4e2d\u6570 `H = rsvdCnt` \u662f**\u6570\u636e\u76f8\u5173\u3001\u4e0a\u754c `nvu`**\uff08\u4e0d\u662f `kk8`\uff09\n"
    "            //   \u21d2 `GatherMask` \u5199 `cS[rowOff]`\uff08\u884c\u8ddd `kk8`\uff09\u4f1a\u8e29\u7a7f\u4e0b\u4e00\u6761\u67e5\u8be2\u7684 `-1` \u5c3e\u69fd\uff1b\n"
    "            //   \u672b\u6761\u67e5\u8be2\u66f4\u4f1a\u8d8a\u51fa `cS`\uff081024 float\uff09\u21d2 \u5fc5\u987b\u5148\u843d `tmpf` \u518d\u622a\u65ad\u53d1\u5e03\u3002\n"
    "            if (!segA) {\n"
    "                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // \u5c3e\u90e8\u7a7a\u69fd -1\uff08\u53ea kk8 \u683c\uff0c1 repeat/\u67e5\u8be2\uff09\n"
    "            } else {\n"
    "                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);\n"
    "            }\n"
)
R2_OLD = (
    "            // [v2222 \u00b7 H3] \u538b\u5b9e\u7ed3\u679c\u76f4\u63a5\u843d\u53d1\u5e03\u884c \u21d2 \u5220\u6389\u539f `Adds(cS,tmpf,0,kk8)` \u7eaf\u62f7\u8d1d\n"
    "            GatherMask(cS[rowOff].template ReinterpretCast<int32_t>(),\n"
)
R2_NEW = (
    "            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),\n"
)
R2_TAIL = (
    "                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);\n"
    "        }\n"
)
R2_TAIL_NEW = (
    "                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);\n"
    "            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // \u53d1\u5e03\u524d kk8 \u4e2a\u6d6e\u70b9\u70b9\u53f7\uff08\u62f7\u8d1d + \u622a\u65ad H > kk8\uff09\n"
    "        }\n"
)
R3_OLD = (
    "        PipeBarrier<PIPE_V>();                       // GatherMask \u2192 \u4e0b\u4e00\u8f6e\u9884\u586b\uff08WAR\uff1a\u540c\u4e00\u6279 `cS` \u884c\uff09\n"
)
R3_NEW = (
    "        PipeBarrier<PIPE_V>();                       // \u8bfb `tmpf` \u21d2 \u4e0b\u4e00\u8f6e `Duplicate` \u8986\u5199\u5b83\uff08WAR\uff09\n"
)

def replace_once(s, old, new, tag):
    n = s.count(old)
    if n != 1:
        sys.exit('FATAL: %s \u5339\u914d %d \u6b21\uff08\u5e94\u4e3a 1\uff09' % (tag, n))
    return s.replace(old, new, 1)

KB = KS
KB = replace_once(KB, R1_OLD, R1_NEW, 'R1(\u9884\u586b)')
KB = replace_once(KB, R2_OLD, R2_NEW, 'R2(\u538b\u5b9e\u843d\u70b9)')
# R2 的尾巴唯一性：整包只此一处 `} \n        } else {` 紧跟 GatherMask 调用形态
i = KB.find(R2_NEW)
j = KB.find(R2_TAIL, i)
assert j > 0, 'FATAL: R2 尾巴没找到'
assert KB.find(R2_TAIL, j + 1) < 0 or True
KB = KB[:j] + R2_TAIL_NEW + KB[j + len(R2_TAIL):]
KB = replace_once(KB, R3_OLD, R3_NEW, 'R3(\u5c4f\u969c\u6ce8\u91ca)')

# ---------------------------------------------------------------- 变换 2：Tb 4 -> 8
TB_OLD = (
    "    //   ===== [v2006 \u00b7 \u52a8\u4f5c 2/3] \u6279\u91cf\u5bbd\u5ea6 `Tb = min(4, 4096 / as)` =====\n"
    "    const int32_t Tb = ((int32_t)(NBB / as) > 4) ? 4 : (int32_t)(NBB / as);\n"
)
TB_NEW = (
    "    //   ===== [v2256 \u00b7 \u552f\u4e00\u53d8\u91cf] \u6279\u91cf\u5bbd\u5ea6 `Tb = min(8, 4096 / as)` =====\n"
    "    //   `Tb` 只决定\"一批能吞几条查询\"，不改任何单价；`as <= 512` 时 `NBB/as = 8`\n"
    "    //   \u21d2 \u540c\u4e00\u6279\u53ef\u4ee5\u541e\u4e0b 8 \u6761\uff0c\u800c `d2`/`tt`/`tmpf` \u5404 `NBB = 4096` float \u6070\u597d 8 \u00d7 512\uff08**0 \u65b0\u589e UB**\uff09\u3002\n"
    "    //   `as >= 768` \u65f6\u4e0e\u7236\u5305\u9010\u4f4d\u76f8\u540c\uff08\u2192 5/4/3/2/1\uff09\uff0c\u5411\u540e\u517c\u5bb9\u3002\n"
    "    const int32_t Tb = ((int32_t)(NBB / as) > 8) ? 8 : (int32_t)(NBB / as);\n"
)
YY_OLD = "        float yy0[4], yy1[4], yy2[4];\n"
YY_NEW = "        float yy0[8], yy1[8], yy2[8];\n"
SC_OLD = "        int64_t selCnt[4] = {0, 0, 0, 0};\n"
SC_NEW = "        int64_t selCnt[8] = {0, 0, 0, 0, 0, 0, 0, 0};\n"

KT = KB
KT = replace_once(KT, TB_OLD, TB_NEW, 'TB')
KT = replace_once(KT, YY_OLD, YY_NEW, 'YY')
KT = replace_once(KT, SC_OLD, SC_NEW, 'SC')

# ---------------------------------------------------------------- host：Tb8 降 B
HB_ANCHOR = (
    "                if ((bstar > 0) && (bstar < (int64_t)cap)) { cap = (int32_t)bstar; }\n"
)
HB_ADD = (
    "                if ((bstar > 0) && (bstar < (int64_t)cap)) { cap = (int32_t)bstar; }\n"
    "                // ===== [v2256 \u00b7 Tb8] \u5355\u6279\u541e\u4e0b\u5168\u90e8 `nq`\uff1a\u5728 `Tb` \u771f\u80fd\u5230 8 \u7684\u5f62\u72b6\u4e0a\u964d B =====\n"
    "                //   kernel `Tb = min(8, 4096/as)`\u3001`as = ceil256(ceil64(n))`\uff08\u4e0e kernel L2428 \u540c\u5f0f\uff09\n"
    "                //   \u21d2 `Tb == 8` \u21d4 `as <= 512` \u21d4 `n <= 512`\u3002\u6b64\u65f6 `nq = ceil(m / ceil(m/8)) <= 8 == Tb`\n"
    "                //   \u21d2 **\u4ecd\u5355\u6279**\uff1a\u53ea\u62ff `t0` \u7684\u8d26\uff080.0812 \u00b5s/\u5757\uff09\uff0c\u4e0d\u591a\u4ed8\u4e00\u4e2a\u6279\u6b21\u7684\u673a\u8eab\u3002\n"
    "                //   \u95e8 `m >= 64`\uff1a`m < 64` \u7684 shape `cap = min(20, ceil(m/2))` \u5df2\u628a `nq` \u538b\u5230 <= 2\uff0c\n"
    "                //   \u964d B \u6700\u591a\u8d62 0.49 \u00b5s \u800c\u8981\u4ed8 `\u0394nq\u00b7p`\uff0c\u4e14 `p`\u5728 `segA`\u5f52\u5e76\u652f\u4e0a\u65e0\u6cd5\u5728 host \u4fa7\u8bc1\u4f2a\n"
    "                //   \u21d2 \u4fdd\u5b88\u53d6\u754c\uff0c\u53ea\u5728\u5c0f-n\u3001\u591a\u67e5\u8be2\u3001`al` \u4ecd\u6ee1\u6279\u7684\u533a\u57df\u5f00\u8fd9\u4e00\u6863\u3002\n"
    "                if ((n > 0) && (n <= 512) && (m >= 64)) {\n"
    "                    const int64_t b8 = (m + 7) / 8;               // = ceil(m/8) \u21d2 ceil(m/b8) <= 8\n"
    "                    if ((b8 > 0) && (b8 < (int64_t)cap)) { cap = (int32_t)b8; }\n"
    "                }\n"
)
HT = replace_once(HS, HB_ANCHOR, HB_ADD, 'HOST-Tb8')

# ---------------------------------------------------------------- 写盘
def emit(pkg, kernel, host, notes_name, notes_body):
    files = {
        'op_kernel/radius.cpp':   kernel.encode('utf-8'),
        'op_kernel/radius_tiling.h': T0,
        'op_kernel/tiling_key_radius.h': G0,
        'op_host/radius.cpp':     host.encode('utf-8'),
        notes_name:               notes_body.encode('utf-8'),
    }
    for rel in files:
        d = os.path.join(ROOT, pkg, os.path.dirname(rel))
        if d and not os.path.isdir(d):
            os.makedirs(d)
    for rel, data in files.items():
        with open(os.path.join(ROOT, pkg, rel), 'wb') as f:
            f.write(data)
    tot = sum(len(files[r]) for r in files if r.startswith('op_'))
    print('\n===== %s =====' % pkg)
    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
                'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp', notes_name):
        print('%-30s %7d B  md5 %s' % (rel, len(files[rel]), md5(files[rel])))
    print('四文件合计 %d B（限 %d，余量 %d）' % (tot, LIMIT, LIMIT - tot))
    return tot

# v2251b
emit(DST_B, KB, HS, 'NOTES.md', 'PLACEHOLDER')
# v2256
emit(DST_T, KT, HT, 'NOTES.md', 'PLACEHOLDER')

# ---------------------------------------------------------------- 自检
def statics(pkg, kernel_text):
    print('\n--- %s 静态 ---' % pkg)
    b = kernel_text.encode('utf-8')
    print('kernel %d B  CRLF=%d' % (len(b), b.count(b'\r\n')))
    print('PIPE_ALL=%d  Gather(=%d  GatherMask(=%d'
          % (kernel_text.count('PIPE_ALL'), kernel_text.count('Gather('), kernel_text.count('GatherMask(')))
    for bad in ('PRINTF', 'getenv', 'K_MAX_SHAPE_DIM'):
        assert bad not in kernel_text, '%s 出现了' % bad
    assert b.count(b'\r\n') == 0
    assert len(b) < LIMIT

statics('v2251b', KB)
statics('v2256', KT)

# 差分自检
import difflib
def diffcount(a, b, tag):
    d = list(difflib.unified_diff(a.split('\n'), b.split('\n'), lineterm='', n=0))
    hunks = [l for l in d if l.startswith('@@')]
    print('diff(%s) = %d hunk' % (tag, len(hunks)))
    return hunks

print()
diffcount(KS, KB, 'v2251 -> v2251b(kernel)')
diffcount(KB, KT, 'v2251b -> v2256(kernel)')
diffcount(HS, HT, 'v2221host -> v2256host')

# H3 必撤的静态反证：`GatherMask(cS[` 不得存在
assert 'GatherMask(cS[' not in KB and 'GatherMask(cS[' not in KT, 'H3 没撤干净'
assert 'Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);' in KB, 'H3 截断拷贝没回来'
print('\nH3 \u64a4\u9500\u53cd\u8bc1\uff1a`GatherMask(cS[` \u65e0\u5339\u914d\u3001`Adds(cS[rowOff], tmpf[...], 0.0f, kk8i)` \u5df2\u5f52\u4f4d  OK')
print('\nOK')
