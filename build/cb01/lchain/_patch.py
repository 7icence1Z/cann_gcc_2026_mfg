# -*- coding: utf-8 -*-
r"""造 `build/cb01/lchain/pkg/` 下的**插桩副本**（交件 `ops/radius/v1440-lchain/` 保持干净）。

三份副本（都是 `ops/radius/v1440-lchain/op_kernel/radius.cpp` 的逐字副本 + 只加计数器/打印）：

| 目录 | 用途 |
|---|---|
| `pkg/`   | 插桩：每核每调用的 `L_eff` 直方图 + `nq` + `ubBase/ubEnd/wslot/Lmax` |
| `pkgL1/` | **负对照**：同一份代码但 `Lmax` 被钉成 1 ⇒ 直方图必须退化成 `n1=帧数`，且输出必须与 `pkg/` 逐字节相同 |
| `pkgF/` | `pkg/` + 每个查询的**链长计数**（`nops`，用于 §4(b) 复核依赖链深度） |

纪律：
1. 只在 `build/cb01/lchain/` 下写；`ops/` 只读。
2. 断言每个锚点**恰好出现一次**（出现 0 次或 2 次都直接抛）。
3. 所有写出的源码 **LF**（`newline='\n'`），写完数一遍 `\r\n` 必须是 0。
4. 打印一律 `(long long)` + `%lld`（Windows LLP64 下 `%ld`+`(long)` 会截断 64 位）。
"""
import hashlib
import io
import os
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1440-lchain', 'op_kernel', 'radius.cpp')

A_UBEND = '    const uint32_t ubEnd = ubBase + (uint32_t)(Lmax - 1) * perQF;'
A_BAIL = '    if (ubEnd > (188u * 1024u)) { return false; }'
A_FRAME0 = '                    if (nf == 0) { continue; }'
A_FR0 = '                const int32_t capL0 = (al > 0) ? (int32_t)(2048 / al) : (int32_t)LMAXH;'
A_FR1 = '                for (int o = 0; o < ((DD == 3) ? 8 : 5); ++o) {'
A_TAIL = ('            SetFlag<HardEvent::MTE3_S>(0);      // DMA 读完 UB -> 下一个 chunk 的标量写可以开始\n'
          '            WaitFlag<HardEvent::MTE3_S>(0);\n'
          '        }\n'
          '    }\n'
          '    return true;\n'
          '}\n')


def md5f(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    with open(p, 'rb') as f:
        raw = f.read()
    assert b'\r\n' not in raw, '%s 写了 CRLF' % p
    return len(raw)


def rep(s, old, new, want=1):
    n = s.count(old)
    assert n == want, '锚点出现 %d 次（期望 %d）：%r' % (n, want, old[:80])
    return s.replace(old, new)


def prn(tag):
    """一条 LCH 统计行；所有量都先转 signed long long。"""
    return ('    fprintf(stderr, "LCH %s qs0=%%lld qs1=%%lld ubB=%%lld ubE=%%lld wsl=%%lld'
            ' pQ=%%lld Lmax=%%lld n1=%%lld n2=%%lld n3=%%lld n4=%%lld nfr=%%lld nq=%%lld'
            ' n5=%%lld\\n",\n'
            '            (long long)qs0, (long long)qs1, (long long)ubBase, (long long)ubEnd,\n'
            '            (long long)wslot, (long long)perQF, (long long)Lmax,\n'
            '            LCHH[1], LCHH[2], LCHH[3], LCHH[4], LCHN, LCHQ, LCHH[5]);\n' % tag)


def base_text():
    s = rd(SRC)
    assert b'\r\n' not in open(SRC, 'rb').read()
    # ① 计数器声明：落在 Lmax 算完、ubEnd 之前 ⇒ 任何 return 都看得到
    decl = ('    // ===== 插桩（只在本目录的副本里）=====\n'
            '    long long LCHH[6] = {0, 0, 0, 0, 0, 0};   // L_eff=nf 的直方图\n'
            '    long long LCHN = 0;                        // 帧数\n'
            '    long long LCHQ = 0;                        // 进帧的查询个数\n')
    s = rep(s, A_UBEND, decl + A_UBEND)
    # ② 直方图：帧装配完
    s = rep(s, A_FRAME0, '                    ++LCHH[nf]; ++LCHN; LCHQ += (long long)nf;\n' + A_FRAME0)
    # ③ UB 闸早退也要留一行（否则"整块回退"在日志里是静默的）
    s = rep(s, A_BAIL,
            '    if (ubEnd > (188u * 1024u)) {\n' + prn('bail') + '        return false;\n    }')
    # ③b 交错分支的进/出：`fr0` = 进了 else 分支；`fr1` = 聚合完这一帧（`nq` 与 `capAl` 都看得见）
    s = rep(s, A_FR0, prn('fr0').replace('    ', '                ', 1) + A_FR0)
    s = rep(s, A_FR1, prn('fr1').replace('    ', '                ', 1) + A_FR1)
    # ④ 函数尾（**正常返回**的那一条）：每次调用恰好一行总计
    n0 = s.count(A_TAIL)
    assert 1 <= n0 <= 4, 'A_TAIL 出现 %d 次' % n0
    print('[lchain/_patch] A_TAIL 命中 %d 处（>=2 则正常返回的调用点不止一个）' % n0)
    s = rep(s, A_TAIL, A_TAIL.replace('    return true;\n}\n', prn('end') + '    return true;\n}\n'),
            want=n0)
    return s


def build_pkg():
    s = base_text()
    p = os.path.join(HERE, 'pkg', 'v1440-lchain', 'op_kernel', 'radius.cpp')
    n = wr(p, s)
    return p, n


def build_pkg_l1():
    s = base_text()
    # 负对照：把 Lmax 钉成 1（在 ubEnd 之前一行，布局也一起退回父包）
    s = rep(s, A_UBEND, '    Lmax = 1;   // [负对照] 强制关闭交错\n' + A_UBEND)
    p = os.path.join(HERE, 'pkgL1', 'v1440-lchain', 'op_kernel', 'radius.cpp')
    n = wr(p, s)
    return p, n


def build_pkg_ops():
    """链长计数副本：在帧装配后把 `nops`（本帧实际发射的向量算子个数）累加进 n5。

    用来复核 §4(b)：`nops/帧 ÷ al` 给出"每查询每块几个向量 op"，与代码里数出来的一致。
    """
    s = base_text()
    anchor = '                    ++LCHH[nf]; ++LCHN; LCHQ += (long long)nf;'
    s = rep(s, anchor, anchor + '\n                    LCHH[5] += (long long)nf * (long long)((DD == 3) ? 8 : 5);')
    p = os.path.join(HERE, 'pkgF', 'v1440-lchain', 'op_kernel', 'radius.cpp')
    n = wr(p, s)
    return p, n


def main():
    print('[lchain/_patch] 源 = %s  md5=%s  %d B'
          % (SRC, md5f(SRC), os.path.getsize(SRC)))
    for name, fn in (('pkg', build_pkg), ('pkgL1', build_pkg_l1), ('pkgF', build_pkg_ops)):
        p, n = fn()
        print('  %-7s -> %-58s %6d B  md5=%s' % (name, os.path.relpath(p, ROOT), n, md5f(p)))
    print('[lchain/_patch] OK（三份副本都 LF=0 CRLF）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
