# -*- coding: utf-8 -*-
"""[v2130] 「删死码能不能改变生成代码」——本地唯一能给出的证据。

做法：借用 `build/v2122_verify.py` 的**同一个** TU 组合器与 40 线程 CSR 驱动
（`compile_tu('csr_B', vec=True, DRV_CSR)`，一字不改其源码，只 monkeypatch 它的
`KERNEL` / `PKG` / `OUTD` 全局），把 v2102 / v2122 / v2130 各编出一个**可执行文件**，
再 `nm -S --size-sort` 读每个函数的机器码字节数。

⚠️ 口径（写进 NOTES 时不许拔高成"判题机代码体积"）：
  * 后端是 **x86 + 我们自己的 CPU shim**，不是 CANV dav-c220 ⇒ 绝对字节数无意义；
  * 能回答的只有一件事：**删掉 `if (const false)` 分支后，编译器留不留代码**。
    v2122 与 v2130 的函数字节数若**逐个相同** ⇒ 那些死分支在 v2122 里早被常量传播删干净，
    「死码体积税」在机器码层面不存在；若不同 ⇒ 才说明删死码真的改了生成代码。
  * `RadiusGridScan` / `RadiusTile4Scan` 的 `noinline` 去掉会**明确**改变生成结构
    （被内联 ⇒ 符号消失 + 调用者变大），这是本包唯一的主动代码生成改动。

用法：python -X utf8 -B build/_v2130_textsize.py
"""
import importlib.util
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUTD = os.path.join(ROOT, 'build', 'v2130_textsize_out')
os.makedirs(OUTD, exist_ok=True)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v22 = load('v2122v', os.path.join(ROOT, 'build', 'v2122_verify.py'))
PKGS = [
    ('v2102', 'v2102-c3-csr-unlock'),
    ('v2122', 'v2122-t32-clean-c3c4c5'),
    ('v2130', 'v2130-clean-slim-us4'),
]


def syms(exe):
    nm = subprocess.run(['nm', '-S', '--size-sort', '--defined-only', exe],
                        capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = {}
    for ln in nm.stdout.splitlines():
        m = re.match(r'^([0-9a-f]+)\s+([0-9a-f]+)\s+([A-Za-z])\s+(.+)$', ln.strip())
        if m:
            out[m.group(4)] = int(m.group(2), 16)
    return out


def main():
    data = {}
    for tag, pkg in PKGS:
        d = os.path.join(OUTD, tag)
        os.makedirs(d, exist_ok=True)
        v22.PKG = pkg
        v22.KERNEL = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
        v22.HOST = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_host', 'radius.cpp')
        v22.OUTD = d
        try:
            exe = v22.compile_tu('csr_B_%s' % tag, True, v22.DRV_CSR)
        except SystemExit as e:
            print('  %-6s 编译失败（跳过）：%s' % (tag, e))
            continue
        data[tag] = syms(exe)
        tot = sum(data[tag].values())
        print('  %-6s 已定义符号 %d 个，合计 %d B' % (tag, len(data[tag]), tot))

    tags = [t for t, _ in PKGS if t in data]
    keys = set()
    for d in data.values():
        keys |= set(d.keys())
    hits = sorted(k for k in keys if ('Radius' in k or 'KernelRadius' in k))
    print('\n  %-56s %9s %9s %9s' % ('符号', *tags))
    hdr = '  %-56s' % ('符号')
    for t in tags:
        hdr += ' %9s' % t
    for k in hits:
        vals = [data[t].get(k, -1) for t in tags]
        line = '  %-56s' % k[:56]
        for v in vals:
            line += ' %9s' % ('-' if v < 0 else v)
        mark = ''
        if len(set(v for v in vals if v >= 0)) > 1:
            mark = '  <-- 不同'
        print(line + mark)
    # 表外汇总（内联进来的辅助函数、std 等）
    print('\n  合计：' + '  '.join('%s=%d B' % (t, sum(data[t].values())) for t in tags))

    if 'v2122' in data and 'v2130' in data:
        a, b = data['v2122'], data['v2130']
        diff = {k: (a.get(k, -1), b.get(k, -1)) for k in set(a) | set(b) if a.get(k, -1) != b.get(k, -1)}
        print('\n  v2122 -> v2130 逐符号差异：%d 处' % len(diff))
        for k, (x, y) in sorted(diff.items(), key=lambda kv: -abs(kv[1][1] - kv[1][0]) if (kv[1][0] >= 0 and kv[1][1] >= 0) else 0):
            print('    %-56s %8s -> %8s' % (k[:56], x, y))


if __name__ == '__main__':
    main()
