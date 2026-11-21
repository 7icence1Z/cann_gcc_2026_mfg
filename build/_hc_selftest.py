# -*- coding: utf-8 -*-
"""Self-test the host-cost driver patcher embedded in build/devlab/entry_hostcost.sh."""
import io
import os
import subprocess
import sys

SH = r'D:\cann_gcc_2026_mfg\build\devlab\entry_hostcost.sh'
TMP = r'D:\cann_gcc_2026_mfg\build\devlab\_hc_selftest.cpp'

s = io.open(SH, encoding='utf-8').read()
body = s.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
print('extracted patcher: %d B' % len(body))

FAKE = '''#include <cstdio>
#include <cmath>
int run_one() {
        std::vector<double> tv;
        for (int it = 0; it < 12; ++it) {
            CK(aclrtSynchronizeStream(stream));
            CK(aclrtRecordEvent(e0, stream));
            CK(aclnnRadius(ws, wsSize, exec, stream));
            CK(aclrtRecordEvent(e1, stream));
        }
        std::sort(tv.begin(), tv.end());
        return 0;
}
'''
io.open(TMP, 'w', encoding='utf-8', newline='\n').write(FAKE)

for attempt in (1, 2):
    r = subprocess.run([sys.executable, '-c', body, TMP], capture_output=True, text=True)
    print('attempt %d rc=%d out=%r' % (attempt, r.returncode, r.stdout.strip()))

out = io.open(TMP, encoding='utf-8').read()
checks = [
    ('probe before sort', out.index('HOSTTILING') < out.index('std::sort(tv.begin()')),
    ('after timing loop', out.index('HOSTTILING') > out.index('aclrtRecordEvent(e1, stream)')),
    ('uses GetWorkspaceSize', out.count('aclnnRadiusGetWorkspaceSize') >= 2),
    ('ctime included', '#include <ctime>' in out),
    ('single injection', out.count('HOSTTILING per_call') == 1),
]
for name, ok in checks:
    print('%-22s %s' % (name, 'OK' if ok else 'FAIL'))
print('RESULT:', 'ALL OK' if all(ok for _, ok in checks) else 'PROBLEMS')
os.remove(TMP)
