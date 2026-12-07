"""临时探针脚本（本地 mutation / 入口可达性测试用；不参与交付）。

用法（顺序）：
  python -B build/uslean2/mut.py clean     # 撤掉之前手工留下的 x1 突变，校验 md5 == 干净版
  python -B build/uslean2/mut.py enter     # 在 RadiusGlobalCSR 入口插 fprintf（只为看它有没有被调用）
  python -B build/uslean2/mut.py restore   # 从备份逐字节恢复干净版
"""
import hashlib
import io
import os
import shutil
import sys

P = r'ops\radius\v2479-c5v8\op_kernel\radius.cpp'
BK = r'build\uslean2\_v2479_kernel_orig.cpp'
CLEAN_MD5 = '81a37c646933c7fecb22e7296313c75f'

ENTER_OLD = '    if (a.seg || a.bn != 40) { return false; }'
ENTER_NEW = ('    fprintf(stderr, "[MUT] CSRenter n=%d m=%d bn=%d dd=%d\\n", (int)a.n, (int)a.m, (int)a.bn, (int)DD);\n'
             + ENTER_OLD)
X1_BAD = 'nAx = (2.0f * rQ > cs[0]) ? 3 : 1;  // MUTATION'
X1_OK = 'nAx = (2.0f * rQ > cs[0]) ? 3 : 2;'


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


mode = sys.argv[1] if len(sys.argv) > 1 else 'clean'

if mode == 'clean':
    s = io.open(P, encoding='utf-8', newline='').read()
    if X1_BAD in s:
        s = s.replace(X1_BAD, X1_OK)
        io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
        print('reverted x1 mutation')
    print('md5 =', md5(P), ' clean =', md5(P) == CLEAN_MD5)
    shutil.copyfile(P, BK)
    print('backup ->', BK)
elif mode == 'enter':
    s = io.open(BK, encoding='utf-8', newline='').read()
    assert s.count(ENTER_OLD) == 1, s.count(ENTER_OLD)
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s.replace(ENTER_OLD, ENTER_NEW))
    print('patched: enter')
elif mode == 'restore':
    shutil.copyfile(BK, P)
    print('restored; md5 =', md5(P), ' clean =', md5(P) == CLEAN_MD5)
