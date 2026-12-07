# -*- coding: utf-8 -*-
# =====================================================================
# [v2230-us4-psync] µs 薄路径的两道 `PIPE_ALL` 精确化
#   母包 = v2221-s4pack-c4dma（T80 回滚后的现行主线，已知良好）
#   唯一变量 = 同步原语（不改任何门、不改 cap、不带 H3/H4/H5/H6/H7）
#
# 为什么从 v2221 起、而不是从 v2225 起：T80（v2229 三合一）µs 四格 +1.61~3.55 µs，
#   三改并发 ⇒ 无法归因；本包只动同步，确保读数可归因。
#
# 两道屏障的位置与合法性（v2221 kernel 的 µs 薄路径上**只有这两道** `PIPE_ALL`；
# 全文件 135 道，其余全在厚路径 / ms 臂）：
#   ① L2519（`DD==2` 解交错的毒尾支、`if (nvu < al)` 内）：S(`SetValue` 毒化)→V(`Duplicate`)。
#      下游只要求这一件事；而同处在飞的 `rawY` MTE2（`DataCopyPad` L2454）的真正消费者是
#      L2552 的 `MTE2_S` ⇒ 在这里 `PIPE_ALL` 会把 y 的 DMA 强行排干、掐掉与标量毒化的重叠
#      （外队实测单道 `PIPE_ALL` 吃 0.4~0.6 µs）。换成 `S_V` 精确事件。
#   ② L2891（函数出口）：此刻**队列已空** —— MTE2 有 L2489 `MTE2_V` / L2552 `MTE2_S` 两道闸，
#      MTE3 有 L2870 `V_MTE3` + L2874 `MTE3_V`，标量读有 L2881 `V_S`。
#      且两个调用点（L3473 `RadiusRunRange`、L6043 `Process`）拿到返回值后**立即 `return`**
#      ⇒ 后面没有任何会与在飞写冲突的指令 ⇒ 直接删掉。
# =====================================================================
import hashlib
import importlib.util
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2230-us4-psync')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

P1_OLD = """            PipeBarrier<PIPE_ALL>();                     // S(标量投毒) → V(下面 Duplicate)"""
P1_NEW = """            // [v2230 · 唯一变量①] `PIPE_ALL` → 精确 `S_V`：下游只要求"标量毒化写完 → 向量可读"。
            //   原来的 `PIPE_ALL` 顺带把在飞的 `rawY` MTE2（L2454 `DataCopyPad`）排干了，
            //   而它的消费者是 L2552 的 `MTE2_S` ⇒ 那次排干纯属白等（外队实测 0.4~0.6 µs/道）。
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);"""
P2_OLD = """                p1[(int64_t)s] = (int64_t)o1i.GetValue(rr * (uint32_t)kk8 + tt2);
            }
        }
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}"""
P2_NEW = """                p1[(int64_t)s] = (int64_t)o1i.GetValue(rr * (uint32_t)kk8 + tt2);
            }
        }
    }
    // [v2230 · 唯一变量②] 删掉出口的 `PIPE_ALL`：此处 `MTE2`（L2489 `MTE2_V` / L2552 `MTE2_S`）、
    //   `MTE3`（L2870 `V_MTE3` + L2874 `MTE3_V`）、标量读（L2881 `V_S`）三路都已各自排干
    //   ⇒ 队列为空，屏障只付费不保序。两个调用点（L3473 `RadiusRunRange` / L6043 `Process`）
    //   拿到 `true` 后**立即 `return`**，内核随之结束，不存在"后续指令与在飞写冲突"。
    return true;
}"""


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


def build():
    os.makedirs(DST, exist_ok=True)
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(DST, f)), exist_ok=True)
        wr(os.path.join(DST, f), rd(os.path.join(SRC, f)))
    k = rd(os.path.join(SRC, FILES[0]))
    k = sub1(k, P1_OLD, P1_NEW, 'P1')
    k = sub1(k, P2_OLD, P2_NEW, 'P2')
    wr(os.path.join(DST, FILES[0]), k)
    return k


def main():
    build()
    tot = 0
    for f in FILES:
        s = rd(os.path.join(DST, f))
        n = len(s.encode('utf-8'))
        tot += n
        print('%-34s %7d B  md5 %s' % (f.replace('op_', ''), n,
                                       hashlib.md5(s.encode('utf-8')).hexdigest()))
    print('total %d B (limit 390000)' % tot)
    k = rd(os.path.join(DST, FILES[0]))
    print('CRLF=%d  PIPE_ALL total=%d  on µs path=%d  S_V pairs=%d'
          % (k.count('\r\n'), k.count('PipeBarrier<PIPE_ALL>'),
             sum(1 for i, ln in enumerate(k.split('\n'), 1)
                 if 'PipeBarrier<PIPE_ALL>' in ln and 2280 <= i <= 2900),
             k.count('SetFlag<HardEvent::S_V>')))
    for tok in ('PRINTF', 'getenv'):
        assert tok not in k


if __name__ == '__main__':
    main()
