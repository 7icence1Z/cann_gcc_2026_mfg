# -*- coding: utf-8 -*-
# build/refamily/mk_v994.py -- 生成 v994-nbpipe：删掉建候选链里的 pipe 屏障（纯删除、零语义变化）
#   Run: python -X utf8 -B build\refamily\mk_v994.py
import io
import os
import shutil
import hashlib

SRC = os.path.join('ops', 'radius', 'v940-c2vec')
DST = os.path.join('ops', 'radius', 'v994-nbpipe')


def md5f(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    rel = os.path.join('op_kernel', 'radius.cpp')
    src = os.path.join(DST, rel)
    with io.open(src, 'r', encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r\n' not in t

    old = '''        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Maxs(v,u.plane(d),lo[d],al);
            PipeBarrier<PIPE_V>();
            Mins(v,v,hi[d],al);
            PipeBarrier<PIPE_V>();
            Sub(u.work,u.plane(d),v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,v,al); }
            else   { Mul(u.dist,u.work,u.work,al); }
            PipeBarrier<PIPE_V>();
        }'''
    new = '''        // ===== [v994] 同一维的 4 条链是"同缓冲顺序 RAW"，向量管道本身保序 ⇒ 中间那 3 条
        //   PipeBarrier<PIPE_V> 是纯税：2026-11-25 读数证明这条链每条 op 被付成 1281 cycle
        //   （= 32 个 64-lane 微指令 × ~40 cycle 全排空），而干净的满宽 op 只要 359 cycle
        //   ⇒ 3.5× 全在屏障里。这里只保留**维末**那一条（它挡的是 `u.work` 的 WAR 与
        //   `u.term` 的下一维 RAW），算术条数、缓冲、结果逐位不变。详见 NOTES.md。
        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Maxs(v,u.plane(d),lo[d],al);
            Mins(v,v,hi[d],al);
            Sub(u.work,u.plane(d),v,al);
            if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,v,al); }
            else   { Mul(u.dist,u.work,u.work,al); }
            PipeBarrier<PIPE_V>();
        }'''
    assert t.count(old) == 1, t.count(old)
    t = t.replace(old, new)
    with io.open(src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)

    notes = io.open(os.path.join(DST, 'NOTES.md'), 'r', encoding='utf-8', newline='').read()
    print('parent radius.cpp md5 =', md5f(os.path.join(SRC, rel)))
    print('child  radius.cpp md5 =', md5f(src))
    print('parent bytes =', os.path.getsize(os.path.join(SRC, rel)),
          ' child bytes =', os.path.getsize(src))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
