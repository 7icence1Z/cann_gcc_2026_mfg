# -*- coding: utf-8 -*-
"""修 v2147 的 y 载入：改成 `RadiusUbDirect` L3092-3110 的**逐字**形态（对齐快路 + 标量回退）。"""
import io
import sys

KF = 'ops/radius/v2147-c6-ub2d/op_kernel/radius.cpp'

OLD_DECL = """    GlobalTensor<float>  gy4;
    GlobalTensor<uint16_t> gyh;
    if (FP16) {
        gyh.SetGlobalBuffer(reinterpret_cast<__gm__ uint16_t *>(a.y));
    } else {
        gy4.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
    }

"""
NEW_DECL = ""

OLD = """        if (FP16) {
            const uint32_t ny = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            DataCopyPad(yi, gyh[(uint32_t)(qg * DD)], {1, (uint32_t)(gn * DD * 2u), 0, 0},
                        {false, 0, 0, 0});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            (void)ny;
        } else {
            const uint32_t ny = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            DataCopy(yi, gy4[(uint32_t)(qg * DD)], ny);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }
"""

NEW = """        {
            const uint32_t nf = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            if (((reinterpret_cast<uint64_t>(a.y) & 31u) == 0u) && (((qg * DD) & 7) == 0)) {
                GlobalTensor<float> gy;
                gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
                DataCopy(yi, gy[(uint32_t)(qg * DD)], nf);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                PipeBarrier<PIPE_ALL>();
            } else {
                for (int64_t t = 0; t < gn; ++t) {
                    float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
                    RadiusLoadPoint<2, false>(a.y, qg + t, y0, y1, y2);
                    yi.SetValue((uint32_t)(t * DD), y0);
                    yi.SetValue((uint32_t)(t * DD + 1), y1);
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
"""


def main():
    txt = io.open(KF, 'r', encoding='utf-8', newline='').read()
    for old, new, tag in ((OLD_DECL, NEW_DECL, 'gy4/gyh 声明'), (OLD, NEW, 'y 载入块')):
        if txt.count(old) != 1:
            print('%s 锚点数 = %d' % (tag, txt.count(old)))
            return 2
        txt = txt.replace(old, new)
    assert '\r' not in txt
    with io.open(KF, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('OK  bytes =', len(txt.encode('utf-8')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
