"""Syntax-check a probe block in an ops/radius/vNNN package with a local g++ shim.

Why: the judge platform reports only "Compile Error" with no log, and a CE costs one
quota unit plus a 10-minute gate. Three probes died that way (v445/v446/v447). This
script extracts ONLY the inlined probe block (the comments immediately above
`namespace radprobe {` through `}  // namespace radprobe`) and compiles it standalone
against `shim_aic.h`.

Usage:  python -B build\\research\\aicshim\\check_probe.py ops/radius/v448-aicexport4
Exit:   0 = syntax OK, 1 = compile error (log printed), 2 = block not found
"""
import io
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SHIM = os.path.join(HERE, 'shim_aic.h')


def extract(path):
    s = io.open(path, encoding='utf-8', errors='surrogateescape', newline='').read()
    ns = s.find('namespace radprobe {')
    if ns < 0:
        return None
    # walk back to the nearest "// =====" banner that opens the probe block
    head = s[:ns]
    marks = [m.start() for m in re.finditer(r'^// ===== \[v\d+', head, re.M)]
    start = marks[-1] if marks else head.rfind('\n', 0, ns) + 1
    end = s.find('}  // namespace radprobe')
    if end < 0:
        return None
    end += len('}  // namespace radprobe')
    blk = s[start:end]
    keep = [L for L in blk.split('\n') if not L.lstrip().startswith('#include')]
    return '\n'.join(keep)


def main():
    pkg = sys.argv[1]
    k = os.path.join(pkg, 'op_kernel', 'radius.cpp')
    blk = extract(k)
    if blk is None:
        print('PROBE BLOCK NOT FOUND in', k)
        return 2
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, 'probe.cpp')
        io.open(src, 'w', encoding='utf-8', newline='\n').write(
            '#include "%s"\n\n%s\n\nint main() { return 0; }\n' % (SHIM.replace('\\', '/'), blk))
        r = subprocess.run(['g++', '-std=c++17', '-fsyntax-only', '-Wall', '-Wextra', src],
                           capture_output=True, text=True)
        if r.returncode == 0:
            print('SYNTAX OK  %s  (%d block lines)' % (k, blk.count('\n') + 1))
            return 0
        print('SYNTAX FAIL %s' % k)
        for line in r.stderr.splitlines():
            if '/probe.cpp' in line or 'error' in line:
                print('   ', line)
        return 1


if __name__ == '__main__':
    sys.exit(main())
