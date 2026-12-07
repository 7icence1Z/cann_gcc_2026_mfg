# -*- coding: utf-8 -*-
import io, os, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2116-t29-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2117-c4-2x-stage3')
FILES = ['op_kernel/radius.cpp', 'op_kernel/tiling_key_radius.h',
         'op_kernel/radius_tiling.h', 'op_host/radius.cpp']
for f in FILES:
    s = os.path.join(SRC, f); d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    raw = open(s, 'rb').read(); open(d, 'wb').write(raw)
    print('%-32s %8d B  md5=%s' % (f, len(raw), hashlib.md5(raw).hexdigest()))

K = os.path.join(DST, 'op_kernel', 'radius.cpp')
txt = io.open(K, encoding='utf-8', newline='').read()
assert '\r\n' not in txt
OLD = """        } else {
        for (int32_t dz = -1; dz <= 1; ++dz) {
            if (DD == 2 && dz != 0) { continue; }
            const int32_t z0 = cz + dz;
            if (z0 < 0 || z0 >= gz) { continue; }
            for (int32_t dy = -1; dy <= 1; ++dy) {
                const int32_t y0 = cy + dy;
                if (y0 < 0 || y0 >= gy) { continue; }
                for (int32_t dx = -1; dx <= 1; ++dx) {
                    const int32_t x0 = cx + dx;
                    if (x0 < 0 || x0 >= gx) { continue; }
                    const int32_t cc = x0 + y0 * gx + z0 * gxy;
                    const int32_t ccnt = u.cTot.GetValue((uint32_t)cc);
                    if (ccnt <= 0) { continue; }
                    sCell[nsl] = cc;
                    sCnt[nsl] = ccnt;
                    ++nsl;
                    used += (ccnt + 7) & ~7;
                    real += ccnt;
                }
            }
        }
        }"""
NEW = """        } else {
        //   ===== [v2117 M1] 邻域按行合并成连续 run：每格 27 次 DataCopyPad -> 9 次（DD=2）=====
        //   依据（逐行核过）：阶段 3 的 cOff 是全局互斥前缀、cTot 是全局逐格计数
        //   （RadiusCsrPrefixVec L3873 Cast(offT, E=前缀-src) / L3878 Cast(totT, src)）=> 格 cc 的数据区恒为
        //   [cOff[cc], cOff[cc]+cTot[cc]) 且 cOff[cc+1] = cOff[cc] + cTot[cc]。
        //   同行内 cc(cx-1)/cc(cx)/cc(cx+1) 必然相邻 => 三格数据在 gSX/gSY/gSJ 里是一段连续区段，
        //   一条 run 只要 1 次 DMA/平面。池内点集合与拼接顺序逐点不变（仍按 x 升序、再 y、再 z），
        //   差别只有「8 对齐补空」从每格一次改为每 run 一次 => used/al 只会变小或不变。
        //   边界格（cx == 0 / cx == gx-1）自动退化成 2 格或 1 格 run，语义与父包逐点相同。
        for (int32_t dz = -1; dz <= 1; ++dz) {
            if (DD == 2 && dz != 0) { continue; }
            const int32_t z0 = cz + dz;
            if (z0 < 0 || z0 >= gz) { continue; }
            for (int32_t dy = -1; dy <= 1; ++dy) {
                const int32_t y0 = cy + dy;
                if (y0 < 0 || y0 >= gy) { continue; }
                const int32_t xlo = (cx > 0) ? (cx - 1) : 0;
                const int32_t xhi = (cx + 1 < gx) ? (cx + 1) : (gx - 1);
                const int32_t cf0 = xlo + y0 * gx + z0 * gxy;
                int32_t rlen = 0, rnz = 0;
                for (int32_t x0 = xlo; x0 <= xhi; ++x0) {
                    const int32_t c1 = u.cTot.GetValue((uint32_t)(cf0 + (x0 - xlo)));
                    if (c1 > 0) { rlen += c1; ++rnz; }
                }
                if (rnz <= 0) { continue; }
                sCell[nsl] = cf0;                     // run 起点格（其 cOff 即区段基址）
                sCnt[nsl] = rlen;                     // run 长度 = 行内各格计数之和
                ++nsl;
                used += (rlen + 7) & ~7;              // 8 lane(=32 B) 对齐，与填充循环的 wr 增量同式
                real += rlen;
            }
        }
        }"""
assert OLD in txt, 'M1 anchor not found'
txt = txt.replace(OLD, NEW, 1)
io.open(K, 'w', encoding='utf-8', newline='\n').write(txt)
b = open(K, 'rb').read()
print('M1 patched: %d B, %d lines, CRLF=%d' % (len(b), txt.count('\n') + 1, b.count(b'\r\n')))
tot = sum(os.path.getsize(os.path.join(DST, f)) for f in FILES)
print('4 files total = %d B (limit 390000)' % tot)
