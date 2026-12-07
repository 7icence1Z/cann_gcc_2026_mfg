# -*- coding: utf-8 -*-
# =====================================================================
# 变异自证：把 `r > 0` 改成 `r >= 0`（1 个字符），看 contract_cases 是否变红。
#
# 为什么用这个变异：
#   C14 说 r=0 ⇒ 该查询整段 (-1,-1)，是**显式特例**（d2=0<=0 本会收自身）。
#   实现里的守门形态是 `canScan = (a.r > 0.0f) || (a.r2 > 0.0f)` 这类判据；
#   把 `>` 改成 `>=` ⇒ r=0 时 canScan 变 true ⇒ 用 r2=0 去扫 ⇒ 收到 d2==0 的点
#   ⇒ 输出与 golden（全 -1）不同。**只改 1 个字符，语义唯一方向：变错。**
#
# 全部动作在 `ops/radius/v2565-legalspec`（本审计的允许命名空间）做副本，跑完 rmtree 删除；
# 基线包一个字节都不碰（finally 里按原始字节复原并断言 md5）。
# =====================================================================
import hashlib
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2552-us4all')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2565-legalspec')
KREL = os.path.join('op_kernel', 'radius.cpp')
CHECK = os.path.join(HERE, 'contract_cases.py')
FLT = sys.argv[1] if len(sys.argv) > 1 else 'ct-r0-same-ign0'
ONLY = sys.argv[2] if len(sys.argv) > 2 else ''   # 只跑某个守门点（定位用）

GUARDS = [
    ('A0', '(a.r > 0.0f) || (a.r2 > 0.0f)', '(a.r >= 0.0f) || (a.r2 > 0.0f)'),
    ('A1', '(a.r > 0.0f) || (a.r2 > 0.0f)', '(a.r >= 0.0f) || (a.r2 > 0.0f)'),
    ('A2', '(a.r > 0.0f) || (a.r2 > 0.0f)', '(a.r >= 0.0f) || (a.r2 > 0.0f)'),
    ('B',  '(r > 0.0f || r2 > 0.0f)',       '(r >= 0.0f || r2 > 0.0f)'),
]


def run_check(pkg):
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', CHECK, pkg, FLT],
                       capture_output=True, env=env)
    txt = (p.stdout + p.stderr).decode('utf-8', 'replace')
    m = re.search(r'FAIL=(\d+) /', txt)
    red = (m is not None and int(m.group(1)) > 0) or p.returncode != 0
    tail = [ln for ln in txt.splitlines() if ln.startswith('ct-') or ln.startswith('FAIL=')]
    return red, tail


def main():
    kb = open(os.path.join(SRC, KREL), 'rb').read()
    md5 = hashlib.md5(kb).hexdigest()
    print('baseline kernel md5 =', md5, len(kb), 'B')
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    try:
        red0, t0 = run_check('v2565-legalspec')
        print('[未变异副本] %s  %s' % ('RED(!)' if red0 else 'GREEN', ' | '.join(t0)))

        live = []
        for tag, old, new in GUARDS:
            if ONLY and tag != ONLY:
                continue
            txt = kb.decode('utf-8')
            if old not in txt:
                print('[%s] 锚点不存在，跳过' % tag)
                continue
            mut = txt.replace(old, new, 1) if tag == 'A0' else None
            # 依次把第 1/2/3 个出现位置各改一次：用"改完再复位第 N 次"的方式唯一定位
            idx = txt.find(old)
            nth = int(tag[1]) if tag.startswith('A') else 0
            pos = -1
            for _ in range(nth + 1):
                pos = txt.find(old, pos + 1)
                if pos < 0:
                    break
            if pos < 0:
                print('[%s] 第 %d 个锚点不存在，跳过' % (tag, nth + 1))
                continue
            mut = txt[:pos] + new + txt[pos + len(old):]
            open(os.path.join(DST, KREL), 'wb').write(mut.encode('utf-8'))
            red, tail = run_check('v2565-legalspec')
            print('[变异 %s] %s  %s' % (tag, 'RED ✓ 被抓' if red else '仍 GREEN ✗ 未被抓',
                                        ' | '.join(tail)))
            if red:
                live.append(tag)
            open(os.path.join(DST, KREL), 'wb').write(kb)   # 复原

        # 复原后复跑：必须回到 GREEN
        open(os.path.join(DST, KREL), 'wb').write(kb)
        red2, t2 = run_check('v2565-legalspec')
        print('[复原后] %s  %s' % ('RED(!)' if red2 else 'GREEN ✓', ' | '.join(t2)))
        print('抓到变异的守门点 =', live if live else '无（本机零覆盖）')
        print('基线文件未触碰：', hashlib.md5(open(os.path.join(SRC, KREL), 'rb').read()).hexdigest() == md5)
    finally:
        if os.path.isdir(DST):
            shutil.rmtree(DST)
        print('已删除临时副本 v2565-legalspec：', not os.path.isdir(DST))


if __name__ == '__main__':
    main()
