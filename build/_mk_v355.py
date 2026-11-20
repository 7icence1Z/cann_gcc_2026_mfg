# -*- coding: utf-8 -*-
"""造 v355-mkword-novec = `v352-maskword` **只摘掉顶层的 `CreateVecIndex`**。

为什么（单变量）：
  `v352-maskword` 已经把 `GatherMask` 整块摘掉了，但**顶层**还留着
  `CreateVecIndex(ixs, 0, NB)`（原给 `GatherMask` 当 src 用的恒等表）。`GatherMask` 一走，
  `ixs` 就**没有任何消费者**了 ⇒ 这行是纯死代码，却是整条稠密内层里**唯一还在的未证 API**。
  本仓 `v332` L562–564 自己记着：「`CreateVecIndex`+`Muls` 版本在 127.0.0.1 之外无处可验，
  本发不赌」；`v344` 那处 L1370 在**死分支**里（其 NOTES §7.3 自认 seg 臂从未被测到）。
  ⇒ 真机上 `CreateVecIndex` **一次都没跑过**。

摘掉之后，稠密内层剩下的**全部**是 v332/第 144 炮 8/8 验过的形态，唯一未证的只剩 `CompareScalar`：
  读 `c3` ⇒ `CreateVecIndex`/`GatherMask` 都无罪，病灶 = `CompareScalar`（或掩码位序）；
  读 `Pass` ⇒ 稠密扫跑通，且这条「标量扫掩码字」本身是提速路径。
"""
import hashlib, io, os, shutil, sys

SRC = r'ops\radius\v352-maskword'
DST = r'ops\radius\v355-mkword-novec'
WANT = '7A326B048E1538187BE715BBF8FCE7EE'
ROOT = r'D:\cann_gcc_2026_mfg'

OLD = '    CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);'
NEW = '''    // [v355] **摘掉顶层 `CreateVecIndex`**：`GatherMask` 已在 v352 里摘掉 ⇒ `ixs` 没有消费者，
    //   这行是纯死代码，却是本包内层里最后一个**真机从未执行过**的 API（v332 L562 自认不敢赌、
    //   v344 的 L1370 在死分支里）。摘掉后内层只剩 v332 8/8 验过的形态 + `CompareScalar`。
    //   槽位 `oIX`（NB*4 B）保留不删：动布局会一次性改变所有槽的地址 ⇒ 多一个变数。'''


def main():
    sp = os.path.join(ROOT, SRC, 'op_kernel', 'radius.cpp')
    b = io.open(sp, 'rb').read()
    md5 = hashlib.md5(b).hexdigest().upper()
    print('src  %s  %d B  md5 %s' % (SRC, len(b), md5))
    assert md5 == WANT, 'ABORT: v352 kernel md5 %s != %s' % (md5, WANT)

    dp = os.path.join(ROOT, DST)
    if os.path.isdir(dp):
        shutil.rmtree(dp)
    shutil.copytree(os.path.join(ROOT, SRC), dp)

    t = io.open(sp, encoding='utf-8', newline='').read()
    assert '\r' not in t, 'ABORT: src has CR'
    n = t.count(OLD)
    print('目标行出现 %d 次' % n)
    assert n == 1, 'ABORT: 目标行出现 %d 次（应为 1）' % n

    t2 = t.replace(OLD, NEW)
    assert 'CreateVecIndex' not in '\n'.join(
        l for l in t2.split('\n') if not l.lstrip().startswith('//')), 'ABORT: 还剩活着的 CreateVecIndex'
    assert '\r' not in t2
    ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, 'ABORT: ctrl chars %r' % ctrl[:10]

    out = os.path.join(dp, 'op_kernel', 'radius.cpp')
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t2)
    nb = io.open(out, 'rb').read()
    print('dst  %s  %d B  md5 %s  (%d 行)' % (DST, len(nb), hashlib.md5(nb).hexdigest().upper(),
                                              t2.count('\n') + 1))
    for fn in sorted(os.listdir(dp)):
        print('   %s' % fn)


main()
