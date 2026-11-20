# -*- coding: utf-8 -*-
"""跑 pre_submit 门禁并把**原样**输出写成 UTF-8 / LF-only 日志（供 NOTES §4 逐字嵌入）。

PowerShell 的 Tee-Object 在中文 Windows 上会写成 UTF-16，导致日志无法直接嵌 md，
所以门禁日志一律由本脚本自己捕获。必须设 PYTHONIOENCODING=utf-8，
否则 pre_submit 用 utf-8 解子进程的 cp936 输出会假 FAIL。

用法: python build/_v221_gate.py [log_path]
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    log = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'build', '_v221_gate_final.log')
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    cmd = [sys.executable, os.path.join(ROOT, 'tools', 'pre_submit.py'),
           'ops/radius/v221-wrapsorted', '--base', 'ops/radius/v218-wrapscan']
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env)
    out = (p.stdout or b'') + (p.stderr or b'')
    text = out.decode('utf-8', errors='replace')
    # 子进程在 Win 上把 '\n' 翻成 '\r\n'；只做行尾归一，不改任何字符
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    with io.open(log, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    data = open(log, 'rb').read()
    assert b'\r\n' not in data, 'log has CRLF'
    sys.stdout.write(text)
    print('rc=%d  log=%s  bytes=%d' % (p.returncode, log, len(data)))
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
