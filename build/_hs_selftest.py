# -*- coding: utf-8 -*-
"""Self-test the host-spin driver patcher embedded in build/devlab/entry_hostspin.sh.

Builds a synthetic driver.cpp that mimics r6_13's structure, runs the same patch logic,
and asserts: (a) the spin block landed right after the e0 record, (b) HSPIN is read,
(c) <ctime> got included, (d) re-running the patcher is idempotent.
"""
import io
import re
import os

SH = r'D:\cann_gcc_2026_mfg\build\devlab\entry_hostspin.sh'
TMP = r'D:\cann_gcc_2026_mfg\build\devlab\_hs_selftest.cpp'

s = io.open(SH, encoding='utf-8').read()
body = s.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
print('extracted patcher: %d B' % len(body))

FAKE = '''#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
int main() {
        for (int it = 0; it < 3; ++it) {
            CK(aclrtSynchronizeStream(stream));
            CK(aclrtRecordEvent(e0, stream));
            CK(aclnnRadius(ws, wsSize, exec, stream));
            CK(aclrtRecordEvent(e1, stream));
        }
}
'''

io.open(TMP, 'w', encoding='utf-8', newline='\n').write(FAKE)

# run the extracted patcher twice (second time must be a no-op)
import subprocess
import sys
PY = sys.executable
for attempt in (1, 2):
    r = subprocess.run([PY, '-c', body, TMP], capture_output=True, text=True)
    print('attempt %d rc=%d out=%r err=%r' % (attempt, r.returncode, r.stdout.strip(), r.stderr.strip()[-200:]))

out = io.open(TMP, encoding='utf-8').read()
checks = [
    ('span after e0', out.index('HSPIN') > out.index('aclrtRecordEvent(e0, stream)')),
    ('spin before launch', out.index('HSPIN') < out.index('aclnnRadius(ws, wsSize, exec, stream)')),
    ('ctime included', '#include <ctime>' in out),
    ('getenv used', 'getenv("HSPIN")' in out),
    ('single injection', out.count('HSPIN=') == 1),
]
for name, ok in checks:
    print('%-20s %s' % (name, 'OK' if ok else 'FAIL'))
print('RESULT:', 'ALL OK' if all(ok for _, ok in checks) else 'PROBLEMS')
os.remove(TMP)
