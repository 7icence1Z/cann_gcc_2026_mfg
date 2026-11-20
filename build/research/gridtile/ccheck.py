"""编译证据：把 v332 的 [CORE-BEGIN..CORE-END] **整段**（fp32 臂 + fp16 臂 + 网格块，全部函数）
拼进 TU 用 g++ 真编译 + 链接。只证明"整份 core 语法/重载/模板都成立"，不涉及 CANN 工具链。
输出 COMPILE.txt（编译器版本 + 命令行 + 退出码 + 可执行文件字节数 + core 段行数/字节数）。"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
GXX = r'C:\mingw64\bin\g++.exe'

sys.path.insert(0, HERE)
import importlib.util


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(HERE, 'ab.py'), 'ab_gridtile')
SIM = AB.SIM

PKGS = [
    ('v328', os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16', 'op_kernel', 'radius.cpp')),
    ('v332', os.path.join(ROOT, 'ops', 'radius', 'v332-gridtile-fp32', 'op_kernel', 'radius.cpp')),
    ('base', os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')),
]


def main():
    ver = subprocess.run([GXX, '--version'], capture_output=True, text=True,
                         encoding='utf-8', errors='replace')
    lines = ['=' * 92,
             '[gridtile] 编译证据（整份 [CORE-BEGIN..CORE-END] 拼 TU + 伪 UB + 伪向量 API）',
             '=' * 92,
             '编译器: ' + (ver.stdout or '').strip().split('\n')[0],
             '完整版本串: ' + ' | '.join(x.strip() for x in (ver.stdout or '').strip().split('\n')),
             '']
    ok = True
    for tag, path in PKGS:
        core = SIM.extract_core(path)
        dv = tag != 'base'
        exe = AB.compose(core, dv, 'ccheck_' + tag)
        tu = os.path.join(HERE, '_tu_ccheck_%s.cpp' % tag)
        cmd = [GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        lines.append('--- %s ---' % tag)
        lines.append('  源: %s' % os.path.relpath(path, ROOT).replace('\\', '/'))
        lines.append('  core 段: %d 行 / %d B（RADIUS_HAVE_VEC=%d）'
                     % (len(core.split('\n')), len(core.encode('utf-8')), 1 if dv else 0))
        lines.append('  TU: %d B' % os.path.getsize(tu))
        lines.append('  cmd: %s' % ' '.join(cmd))
        lines.append('  exit=%d  exe=%d B' % (p.returncode, os.path.getsize(exe) if p.returncode == 0 else -1))
        if p.returncode != 0:
            ok = False
            lines.append('  !! stderr:')
            lines.append((p.stderr or '')[:4000])
        lines.append('')
    txt = '\n'.join(lines)
    print(txt)
    with io.open(os.path.join(HERE, 'COMPILE.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt + '\n')
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
