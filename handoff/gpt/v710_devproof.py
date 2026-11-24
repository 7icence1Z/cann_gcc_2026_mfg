# -*- coding: utf-8 -*-
"""v710-cubedist 的**设备侧零税证明**（不依赖真机，强度高于"逐行相同"）。

问题：v710 的 `op_kernel/radius.cpp` 比 v648 大 +13.6 KB（源码），lead 担心纯体量税。
事实：新增的每一行都在 `#if defined(RADIUS_CUBE_ARM)` 之内，而

    RADIUS_CUBE_ARM <== RADIUS_CUBE_SIM (仅在 !defined(__CCE_AICORE__) 时置 1) || RADIUS_CUBE_DEV(默认 0)

⇒ 判题机的 ccec 编译（`__CCE_AICORE__` 已定义、没人定义 RADIUS_CUBE_DEV）里，**整块被预处理掉**，
编译产物里一个字节都不存在 ⇒ 体量税 = 0、UB 布局移位 = 0、指令条数 = 0。

本脚本用**同一套脚手架**把两个包的核心区各编一个 TU，然后 `g++ -E -P -D__CCE_AICORE__`
输出**预处理后的 token 流**，逐字节比较：
  * 相同 ⇒ 真机上两包的**翻译单元完全一致** ⇒ 目标产物逐字节相同（这是"不是逻辑相同"的硬证据）；
  * 不同 ⇒ 打印首个差异位置与上下文。

用法： python -B handoff\\gpt\\v710_devproof.py
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, 'v710_self')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

BASE = 'v648-finegate'
NEW = 'v710-cubedist'


def compose(pkg, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    parts = [
        '// devproof',                              # 首行必须一致，否则 -E 输出天然不同
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    return '\n'.join(parts)


def preprocess(pkg):
    tu = os.path.join(OUTD, '_devproof_%s.cpp' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(compose(pkg, 'D'))
    p = subprocess.run([ab.GXX, '-E', '-P', '-std=c++17', '-D__CCE_AICORE__', tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('预处理失败: %s' % pkg)
    return p.stdout


a = preprocess(BASE)
b = preprocess(NEW)

# 顺带给出源码增量，便于报账
src = {}
for pkg in (BASE, NEW):
    fp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    src[pkg] = len(open(fp, 'rb').read())

print('设备侧 TU（-D__CCE_AICORE__ 预处理后，去空白行标记）:')
print('  %-14s %d B' % (BASE, len(a)))
print('  %-14s %d B' % (NEW, len(b)))
print('  源码          %d B  ->  %d B   (+%d B)' % (src[BASE], src[NEW], src[NEW] - src[BASE]))
ok = (a == b)
if not ok:
    lim = min(len(a), len(b))
    p = next((i for i in range(lim) if a[i] != b[i]), lim)
    print('\n首个差异 @ %d：\n  base: %r\n  new : %r' % (p, a[max(0, p - 120):p + 200], b[max(0, p - 120):p + 200]))
print('')
print('RESULT: %s —— 判题机构建里两包%s' %
      ('PASS' if ok else 'FAIL', '翻译单元逐字节相同（体量税 = 0）' if ok else 'TU 不同（有税）'))
sys.exit(0 if ok else 1)
