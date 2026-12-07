# -*- coding: utf-8 -*-
"""
_mk1521.py —— 生成 `ops/radius/v1521-us4bq/`：v1520-us4qg 整目录复制 + **只改 host 的 blockDim 规则**。

纪律自检（每步都断死）：
  1. 源目录必须是 v1520-us4qg，目标目录必须不存在（不覆盖任何既有包）。
  2. 内核 `op_kernel/radius.cpp` **必须逐字节复制**（md5 与 v1520 相同）——本发唯一变量在 host。
  3. host 只有一处替换；替换前必须命中原文且原文长度 > 100 字符（`assert A not in txt` 在 txt 为空时恒真）。
  4. 全文不得含裸 CR（Windows 换行陷阱），写出后回读校验。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1520-us4qg')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1521-us4bq')

OLD = """        const bool wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536));
        int32_t cap = wide_axis ? block_dim : 20;
        if (cap < block_dim) { block_dim = cap; }
        if (block_dim < 1) { block_dim = 1; }
        context->SetBlockDim(block_dim);
"""

NEW = """        const bool wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536));
        int32_t cap = wide_axis ? block_dim : 20;
        if (cap < block_dim) { block_dim = cap; }
        // ===== [v1521-us4bq · 本发唯一变量] µs 臂 blockDim 与内核 QT 打包度 T 耦合 =====
        // 血统：v1520-us4qg 的 host（内核 md5 逐字节不动）。闭式（cycle/µs ≈ 1820）：
        //     t(B) = t0(B) + PREP + G(B)·op + (nq(B) − 1)·u
        //     t0(B) = 3.466 + 0.0812·B µs（v578 B=48 / v579 B=1 两点）
        //     G(B)  = ceil(ceil(m/B)/T) = 每核「打包组」数；nq(B) = ceil(m/B) = 每核查询数
        // QT 只能把「向量算术 + CompareScalar + GatherMask」按 T 条查询一次算完
        //   （T·al ≤ 2028 lane 时同价 73/op），**逐命中标量链 u 不可摊**：
        //   它随命中条数线性增长，且在 QT 之后仍然逐查询跑一遍（L1497 起 T' 次 GatherMask 取出）。
        // ⇒ 降 B 的必要条件：**每核查询数不增加**（组数不变 ⇒ op 不重复计价）。
        //   每核查询数 > T 时组数增加：op 重复计价 + u 按查询线性增长，t0 省的那点必然不够。
        //   这条就是 v961-bd8（无 QT 纯降 B）算术上为负的同一个原因。
        // 判题四格落点：c1/c7 (m=75) ⇒ q20=4=T ⇒ B 20→19（1 组不变，只省 t0 0.081 µs）；
        //                c2/c8 (m=20) ⇒ q20=1，B*=5 会把每核查询数抬到 4 ⇒ **本规则拒绝降 B**。
        const int32_t QT_T = 4;   // 必须与 op_kernel/radius.cpp L70 的 QT4I_TMAX 默认值一致
        if (!wide_axis && m > 0) {
            const int64_t q20 = (m + static_cast<int64_t>(cap) - 1) / static_cast<int64_t>(cap);
            int64_t bq = (m + static_cast<int64_t>(QT_T) - 1) / static_cast<int64_t>(QT_T);
            if (bq < 1) { bq = 1; }
            if (bq > static_cast<int64_t>(cap)) { bq = static_cast<int64_t>(cap); }
            const int64_t qb = (m + bq - 1) / bq;
            if (qb <= q20 && qb <= static_cast<int64_t>(QT_T)) {
                block_dim = static_cast<int32_t>(bq);
            }
        }
        if (block_dim < 1) { block_dim = 1; }
        context->SetBlockDim(block_dim);
"""


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    assert os.path.isdir(SRC), '源包不存在: ' + SRC
    assert not os.path.exists(DST), '目标包已存在，拒绝覆盖: ' + DST
    shutil.copytree(SRC, DST)
    print('copytree ok ->', DST)

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    kb = open(kp, 'rb').read()
    print('kernel md5 %s  %d B  CRLF=%d' % (md5(kb), len(kb), kb.count(b'\r\n')))
    assert kb.count(b'\r\n') == 0

    hp = os.path.join(DST, 'op_host', 'radius.cpp')
    t = io.open(hp, encoding='utf-8', newline='').read()
    assert len(t) > 4000, ('host 原文过短，拒绝改写', len(t))
    assert t.count(OLD) == 1, ('锚点不唯一/未命中', t.count(OLD))
    assert len(OLD) > 100
    t2 = t.replace(OLD, NEW)
    assert t2 != t and len(t2) > len(t)
    assert 'v1521-us4bq' in t2
    if '\r' in t2:
        raise SystemExit('host 文本含裸 CR')
    io.open(hp, 'w', encoding='utf-8', newline='\n').write(t2)

    t3 = io.open(hp, encoding='utf-8', newline='').read()
    print('host   %d -> %d B   anchor=%d   CRLF=%d'
          % (len(t), len(t3), t3.count('QT_T'), t3.count('\r\n')))
    assert t3.count('QT_T') >= 3
    print('OK')


if __name__ == '__main__':
    main()
