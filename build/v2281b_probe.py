# -*- coding: utf-8 -*-
"""v2281b-probe-nospok：**本地探针包，永不提交**。

目的：本机 hostsim 的 `RadiusSortCalib` 在 DD==2 上四条腿全过（spNmax=1024）⇒ c3 在本地走
  `spOK=true` 的批量臂，`qsArm`/96-lane/256-lane 那三段**一次都不执行**（本地 c3 计数 = 纯 calib 120/600
  就是证据）。判题机世界 B（spNmax=256）走的正是这条本地死路 ⇒ 必须强制造一个"spOK 恒 false"的探针包，
  才能让 golden 逐字节对拍覆盖到 v2281 新增的 256-lane 分支。

唯一改动：在 `spOK = spCal && (al64 <= spNmax);` 之后加一行 `spOK = false;`（探针）。
"""
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2281-c3-runsort')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2281b-probe-nospok')
KER = os.path.join(DST, 'op_kernel', 'radius.cpp')

OLD = ('                spOK = spCal && (al64 <= spNmax);\n'
       '            }\n'
       '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n')
NEW = ('                spOK = spCal && (al64 <= spNmax);\n'
       '            }\n'
       '            // [v2281b · 本地探针] 强制走判题机世界 B（spNmax=256 ⇒ spOK 恒 false）的臂，\n'
       '            //   只为让 golden 对拍到 v2281 的 256-lane 分支。**本包不提交**。\n'
       '            spOK = false;\n'
       '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n')


def main():
    if os.path.isdir(DST):
        print('目标已存在：%s' % DST)
        return 1
    shutil.copytree(SRC, DST)
    with open(KER, 'rb') as f:
        raw = f.read()
    txt = raw.decode('utf-8')
    c = txt.count(OLD)
    print('[probe] 命中 %d 次' % c)
    if c != 1:
        print('RESULT: PATCH FAILED')
        return 1
    txt = txt.replace(OLD, NEW)
    out = txt.encode('utf-8')
    assert b'\r\n' not in out
    with open(KER, 'wb') as f:
        f.write(out)
    print('字节 %d / CRLF %d / md5 %s' % (len(out), out.count(b'\r\n'), hashlib.md5(out).hexdigest()))
    print('RESULT: PROBE OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
