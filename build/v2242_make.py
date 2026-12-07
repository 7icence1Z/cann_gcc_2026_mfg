# -*- coding: utf-8 -*-
# =====================================================================
# [v2242-us4-floor] µs 四格「空核/启动底」收口包
#   母包 = v2225-us4-lowb（= v2221 + H3/H4/H5/H6/H7，本身无 #define K_MAX_SHAPE_DIM）
#   本包 = v2225 的全部低 B 杠杆  ∪  v2230 的两道 `PIPE_ALL` 精确化  ∪  1 处编译期臂裁剪
#          **且不含任何 `#define`**（T80 = v2229-t79-combo 的三合一里唯一被证伪的一项）
#
# 唯一变量族 = 「µs 薄路径的启动/入口成本」，三个子项，每一项都是**判题四格语义 no-op**：
#   E1  L2533  `PIPE_ALL` → `S_V`（= v2230 ①；同在飞的 y-`DataCopyPad` 不该被顺手排干）
#   E2  L2900  删出口 `PIPE_ALL`（= v2230 ②；三路队列已各自排干，两个调用点拿到 true 立即 return）
#   E3  L3499/L3508  `if constexpr (!USE_CSR)` → `(!USE_CSR && !SMALL_US)`
#       ⇒ `RadiusTile4Scan`（448 行）**不再进 `SMALL_US=1` 的编译单元**。
#       依据 = 它自己的入口门对判题四格全部 return false：
#         L1253 `if constexpr (DD != 2) return false;`  → c1(D=3) / c7(D=3) 编译期就否
#         L1264 `if (a.seg || a.ignSame) return false;` → c2(D=2, bx>1 ⇒ seg) 否
#         L1265 `if (a.bx != 1 || a.by != 1) return false;` → c8(bx=1 ∧ by>1) 否
#       机制先例 = v2030 的 `USE_CSR` 轴：把 ms 臂从 µs 编译单元里切出去，c3 77.6→69.7 µs（+7.9）。
# =====================================================================
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2225-us4-lowb')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2242-us4-floor')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

BASE_MD5 = {
    'op_kernel/radius.cpp': '5A00D0033E4A1AF24C3475F289EABD46',
    'op_host/radius.cpp': 'E3CA48D683F9C0769FA0BA2CFEC7BBED',
}

E1_OLD = """            PipeBarrier<PIPE_ALL>();                     // S(标量投毒) → V(下面 Duplicate)"""
E1_NEW = """            // [v2242 · E1] `PIPE_ALL` → 精确 `S_V`：下游只要求"标量毒化写完 → 向量可读"。
            //   原来的 `PIPE_ALL` 顺带把在飞的 `rawY` MTE2 排干了，而它的消费者是下游的
            //   `MTE2_S` ⇒ 那次排干纯属白等。`[UNVERIFIED]` 外队口径 0.4~0.6 µs/道，
            //   本仓口径（v836：加 2904 道只让 c4 +0.36%）是 ≈1 cycle/道 ⇒ 必须真机读。
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);"""

E2_OLD = """                p1[(int64_t)s] = (int64_t)o1i.GetValue(rr * (uint32_t)kk8 + tt2);
            }
        }
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}"""
E2_NEW = """                p1[(int64_t)s] = (int64_t)o1i.GetValue(rr * (uint32_t)kk8 + tt2);
            }
        }
    }
    // [v2242 · E2] 删掉 `RadiusSmallDirect` 出口的 `PIPE_ALL`：此处 MTE2 / MTE3 / 标量读三路
    //   都已各自用精确事件排干 ⇒ 队列为空，屏障只付费不保序。两个调用点
    //   （`RadiusRunRange` L3482、`Process` 快路径）拿到 `true` 后**立即 `return`**。
    return true;
}"""

E3_OLD = """            if constexpr (!USE_CSR) {"""
E3_NEW = """            if constexpr (!USE_CSR && !SMALL_US) {"""


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def sub1(t, old, new, tag):
    c = t.count(old)
    if c != 1:
        raise SystemExit('[FATAL] %s 锚点命中 %d 次（要求 1）' % (tag, c))
    return t.replace(old, new, 1)


def sub_n(t, old, new, tag, want):
    c = t.count(old)
    if c != want:
        raise SystemExit('[FATAL] %s 锚点命中 %d 次（要求 %d）' % (tag, c, want))
    return t.replace(old, new)


def build():
    os.makedirs(DST, exist_ok=True)
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(DST, f)), exist_ok=True)
        wr(os.path.join(DST, f), rd(os.path.join(SRC, f)))
    # 母包完整性守卫
    for f, want in BASE_MD5.items():
        got = hashlib.md5(rd(os.path.join(SRC, f)).encode('utf-8')).hexdigest().upper()
        if got != want:
            raise SystemExit('[FATAL] 母包 %s md5=%s ≠ 台账 %s' % (f, got, want))
    k = rd(os.path.join(SRC, FILES[0]))
    if 'K_MAX_SHAPE_DIM' in k:
        raise SystemExit('[FATAL] 母包含 K_MAX_SHAPE_DIM（T80 污染），拒绝复制')
    n_t4_before = k.count('RadiusTile4Scan')
    k = sub1(k, E1_OLD, E1_NEW, 'E1')
    k = sub1(k, E2_OLD, E2_NEW, 'E2')
    k = sub_n(k, E3_OLD, E3_NEW, 'E3', 2)
    # `if constexpr` 的假支仍留在源码里（只是不再被实例化）⇒ 校验的是**守卫形态**，
    # 不是 `RadiusTile4Scan` 的字符数。两处调用点必须都落在 `!SMALL_US` 的假支里。
    if k.count(E3_OLD) != 0:
        raise SystemExit('[FATAL] 旧的 `!USE_CSR` 守卫仍有残留')
    if k.count(E3_NEW) != 2:
        raise SystemExit('[FATAL] 新守卫命中 %d 次（要求 2）' % k.count(E3_NEW))
    if k.count('RadiusTile4Scan') != n_t4_before:
        raise SystemExit('[FATAL] 意外改动了 Tile4Scan 调用点')
    wr(os.path.join(DST, FILES[0]), k)
    return k


def main():
    k = build()
    tot = 0
    for f in FILES:
        s = rd(os.path.join(DST, f))
        n = len(s.encode('utf-8'))
        tot += n
        print('%-34s %7d B  md5 %s' % (f.replace('op_', ''), n,
                                       hashlib.md5(s.encode('utf-8')).hexdigest()))
    print('total %d B (limit 390000, headroom %d)' % (tot, 390000 - tot))
    mus = sum(1 for i, ln in enumerate(k.split('\n'), 1)
              if 'PipeBarrier<PIPE_ALL>' in ln and 2289 <= i <= 2906)
    print('CRLF=%d  PIPE_ALL total=%d  on SmallDirect(2289-2906)=%d  S_V=%d  SyncAll=%d'
          % (k.count('\r\n'), k.count('PipeBarrier<PIPE_ALL>'), mus,
             k.count('SetFlag<HardEvent::S_V>'), k.count('SyncAll')))
    print('Tile4Scan refs=%d  (1 = 只剩定义，µs 单元不再实例化)'
          % k.count('RadiusTile4Scan'))
    for tok in ('PRINTF', 'getenv', 'K_MAX_SHAPE_DIM'):
        assert tok not in k, tok
    print('[OK]')


if __name__ == '__main__':
    main()
