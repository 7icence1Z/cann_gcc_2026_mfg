"""Build-only attribution probes (NOT deliverable packages).

p1 = prep + 查询扫描循环，但跳过「段末整行装配 + 落盘」 -> 拆出 tail 占比
p2 = 只做 x 首块 DataCopy 就 return                 -> 拆出 prep/launch floor
产物：build/v2607qt/p1/op_kernel/radius.cpp, build/v2607qt/p2/op_kernel/radius.cpp
"""
import hashlib
import io
import os
import shutil

SRC = 'ops/radius/v2607-c6qtile'
DSTS = ['build/v2607qt/p1', 'build/v2607qt/p2']

MARK1 = "            // ================= [v2063 · 本包唯一变量] 段末整行装配"
INJ1 = "            continue;   // PROBE1: skip row assembly + writeback\n"
MARK2 = "        // ===== [v2474 · 本包唯一变量] 索引表建表 O(n) 标量 → O(log n) 向量倍增 =="
INJ2 = "        return true;   // PROBE2: stop after first x DataCopy (prep floor)\n"


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    for d in DSTS:
        if os.path.isdir(d):
            shutil.rmtree(d)
        shutil.copytree(SRC, d)
        print('copied ->', d)

    for d, mark, inj in ((DSTS[0], MARK1, INJ1), (DSTS[1], MARK2, INJ2)):
        p = os.path.join(d, 'op_kernel', 'radius.cpp')
        with io.open(p, 'r', encoding='utf-8', newline='') as f:
            t = f.read()
        assert '\r\n' not in t
        c = t.count(mark)
        assert c == 1, (p, 'anchor count', c)
        t2 = t.replace(mark, inj + mark)
        with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t2)
        b = t2.encode('utf-8')
        assert b'\r\n' not in b
        print('%-18s %7d B  +%d B  md5 %s' % (p, len(b), len(b) - len(t.encode('utf-8')), md5(b)))


main()
