# -*- coding: utf-8 -*-
"""v2234-s5evt-fix：修掉 lead 审计抓到的第 4 处**真机必炸**竞争（v2233 的 L5334 只补了 S→V）。

v2233 第 4 处把 `PipeBarrier<PIPE_ALL>()` 换成只有 `S_V` —— 漏了两条边：
  (a) **V→V**：`spOK` 批尾 `Cast(rw, u.dd[...])` 是 V 写 `u.row32`；最后一轮 `tq == nb-1` 时
      L5224 的 `if (tq+1 < nb) { PipeBarrier<PIPE_V>(); }` **不执行** ⇒ 紧随的 L5337
      `Cast(u.row64(), u.row32)` 是 V 读 ⇒ 真机 RAW 冒险（c3/c5 必中）。
  (b) **V→S**：`kW && kScal` 时 L5336 `RADIUS_ROWSCAL(..., u.row32, ...)` 是**标量**读 `u.row32`。
另外顺手把 `qcb/qif` 装载后的 `PIPE_ALL` 也换掉：该处 5 个消费者**全是标量 `GetValue`**
（v2221 L5128/5153/5173/5209/5222/5334，`grep qcb|qif` 全文核过）⇒ 只需 `MTE2→S`。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2233-s5evt')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2234-s5evt-fix')

OLD4 = """                    // [v2233] 原 `PipeBarrier<PIPE_ALL>()`：`rw` 是标量 `SetValue` 写的、消费者是 `Cast`（V）⇒ 只有 S→V
                    //   紧跟的 `PipeBarrier<PIPE_V>()` 仍按纪律 0 保留，V(写) → MTE3(搬出) 的边由既有事件承担
                    SetFlag<HardEvent::S_V>(0);
                    WaitFlag<HardEvent::S_V>(0);
"""

NEW4 = """                    // [v2234] 原 `PipeBarrier<PIPE_ALL>()` 覆盖三条依赖边，逐条补回（lead 审计 T81）：
                    //   (a) V→V：`spOK` 批尾 `Cast(rw, u.dd[..])` 是 V 写 `u.row32`，而最后一轮
                    //       `tq == nb-1` 时 `if (tq+1 < nb) { PipeBarrier<PIPE_V>(); }` **不执行**
                    //       ⇒ 紧随的 `Cast(u.row64(), u.row32)` 会读到未落地的数据 ⇒ 必须在此补一道。
                    //   (b) S→V：`rw` 由标量 `SetValue` 写，`Cast` 是 V 读。
                    //   (c) V→S：`kW && kScal` 时 `RADIUS_ROWSCAL` 是 S 读 `u.row32`。
                    //   V→MTE3 不在此补：由紧跟的 `SetFlag/WaitFlag<V_MTE3>`（父包既有）承担。
                    PipeBarrier<PIPE_V>();
                    SetFlag<HardEvent::S_V>(0);
                    WaitFlag<HardEvent::S_V>(0);
                    if (kW && kScal) {
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                    }
"""

# qcb/qif 装载后的满排空：5 个消费者全是标量 GetValue ⇒ 只需 MTE2→S
OLD5 = """                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
"""
NEW5 = """                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                // [v2234] 原 `PipeBarrier<PIPE_ALL>()`：本批 `qcb/qif` 的消费者**全部是标量 `GetValue`**
                //   （L5128/5153/5173/5209/5222/5334，全文 grep `qcb|qif` 核过，无向量消费者）
                //   ⇒ 只有 MTE2→S 一条边。批尾（qp 循环末）的 `PIPE_ALL` 保留 ⇒ 下一轮 MTE2 覆写前仍有满排空。
                SetFlag<HardEvent::MTE2_S>(0);
                WaitFlag<HardEvent::MTE2_S>(0);
"""


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    assert t.count(OLD4) == 1, 'v2233 第 4 处锚点命中 %d' % t.count(OLD4)
    t = t.replace(OLD4, NEW4)
    # 同一段 `qcb/qif` 装载在 4 个臂里都出现（spOK / halo / 另外两臂），只改**第一处 = spOK 臂**
    assert t.count(OLD5) >= 1, 'qcb/qif 锚点命中 0'
    print('qcb/qif 锚点命中 %d 处，只改第一处（spOK 臂，行号最小）' % t.count(OLD5))
    t = t.replace(OLD5, NEW5, 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)

    print('PIPE_ALL 真道数 =', t.replace('`PipeBarrier<PIPE_ALL>()`', '').count('PipeBarrier<PIPE_ALL>()'))
    for ev in ('V_MTE2', 'MTE2_V', 'V_S', 'S_V', 'MTE2_S'):
        print('  SetFlag<%s> = %d' % (ev, t.count('SetFlag<HardEvent::%s>' % ev)))
    print('CRLF =', t.count('\r\n'))
    print('PRINTF/getenv/cstdio/iostream =', sum(t.count(w) for w in ('PRINTF', 'getenv', 'cstdio', 'iostream')))
    print('noinline =', t.count('__attribute__((noinline))'))
    tot = 0
    for dp, _, fs in os.walk(DST):
        for g in fs:
            if g == 'NOTES.md':
                continue
            n = os.path.getsize(os.path.join(dp, g))
            tot += n
            print('  %-28s %7d' % (os.path.relpath(os.path.join(dp, g), DST), n))
    print('4 文件合计 =', tot, ' 余量 =', 390000 - tot)


if __name__ == '__main__':
    main()
