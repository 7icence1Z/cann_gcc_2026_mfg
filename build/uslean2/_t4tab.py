# -*- coding: utf-8 -*-
"""造 `ops/radius/v2474-t4tab`：**唯一变量** = `RadiusTile4Scan` 的索引表建表
（父包 L1386–1395 的 O(n) 标量写）换成 `RadiusGridScan` 已有的 O(log n) `Adds` 倍增版
（父包 L934–949，`v2019` 同款），`st` 由 `DD*4` 改成 `1`。

父包 = `ops/radius/v2335-us4-fma`（kernel 340 492 B / md5 6c4387b2b496c7750af718932ce9b9d9）。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')

OLD = """        {
            const uint32_t st = 1u;
            uint32_t e = 0;
            for (; e + 1u < (uint32_t)NB; e += 2u) {
                const uint64_t lo = (uint64_t)(e * st);
                const uint64_t hi = (uint64_t)((e + 1u) * st);
                ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
            }
            if (e < (uint32_t)NB) { ix.SetValue(e, e * st); }
        }
        PipeBarrier<PIPE_ALL>();"""

NEW = """        // ===== [v2474 · 本包唯一变量] 索引表建表 O(n) 标量 → O(log n) 向量倍增 ==
        // 逐字同 `RadiusGridScan` L934–949（`v2019`），只把步长 `DD*4` 换成 `1`：
        // 这张表的内容是 `ix[j] = j`（`st=1`），父包用 `int64` 同址视图一次写两个相邻 int32 表项，
        // 共 `NB/2 = 1024` 次 UB 标量写/核；本包改成 8 次 seed + `ceil(log2(NB/8))` 次 `Adds<int32_t>`。
        // 写出的字节与父包**逐位相同**（同一块 UB、同一组 int32 值，整数加法无舍入 ⇒ 无相对误差问题）。
        {
            LocalTensor<int32_t> ixt = ix.template ReinterpretCast<int32_t>();
            const uint32_t ntab = (uint32_t)NB;
            const uint32_t seed = (ntab < 8u) ? ntab : 8u;
            for (uint32_t j = 0u; j < seed; ++j) {
                ixt.SetValue(j, (int32_t)j);
            }
            PipeBarrier<PIPE_ALL>();
            for (uint32_t sp = 8u; sp < ntab; sp <<= 1) {
                const uint32_t cnt = ((ntab - sp) < sp) ? (ntab - sp) : sp;
                const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
                Adds(ixt[sp], ixt, (int32_t)sp, c8);
                PipeBarrier<PIPE_V>();
            }
        }
        PipeBarrier<PIPE_ALL>();"""


def main():
    src = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    raw = io.open(src, 'rb').read()
    md5 = hashlib.md5(raw).hexdigest()
    print('父包 kernel %d B md5 %s CRLF=%d' % (len(raw), md5, raw.count(b'\r\n')))
    s = raw.decode('utf-8')

    assert s.count(OLD) == 1, '父包定位失败：OLD 出现 %d 次' % s.count(OLD)
    s = s.replace(OLD, NEW)
    # 只改一处：确认没有别的改动面
    assert 'ix64.SetValue' not in s, '旧建表还有残留'
    assert s.count('ixt.SetValue(j, (int32_t)j);') == 1

    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp'):
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            io.open(d, 'w', encoding='utf-8', newline='\n').write(s)
        else:
            io.open(d, 'wb').write(io.open(os.path.join(SRC, rel), 'rb').read())

    out = io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'rb').read()
    assert out.count(b'\r\n') == 0, 'CRLF %d' % out.count(b'\r\n')
    print('v2474-t4tab kernel %d B md5 %s CRLF=%d (+%d B)'
          % (len(out), hashlib.md5(out).hexdigest(), out.count(b'\r\n'), len(out) - len(raw)))


if __name__ == '__main__':
    main()
