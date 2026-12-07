# -*- coding: utf-8 -*-
"""[v2283] 在 CORE 段内插入 c6 独立 UB 臂的骨架（RadiusC6Ub 字节账 + static_assert）。

幂等：每次都从 v2278 父包取干净 base，再插入，绝不叠加。
CORE 段 = 门禁真正编译的区间（[CORE-BEGIN] L12 .. [CORE-END] L5728）——
插在 CORE-END **之后**的代码门禁看不见（v2283 第一版就踩了这个），必须插在前面。
"""
import io, os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2278-c6-rowdirect', 'op_kernel', 'radius.cpp')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2283-c6-ubsort', 'op_kernel', 'radius.cpp')
MARK = '// ======== [CORE-END] ========'

BLOCK = r'''
// ============================================================================
// [v2283 · 独立 UB 臂] `RadiusC6Ub` —— 只服务 c6 形状，与 `RadiusCsrUB<DD>` 零共享
//   门：DD==2 && !FP16 && !a.seg && bx==1 && by==1 && n<=8192 && kk<=64
//
//   字节账（自律线 188*1024 = 192512 B；本臂查询阶段 187 680 B、排序阶段 131 072 B）：
//     常驻  px[8192] 32768 + py[8192] 32768 + pid[8192] 32768 + cOff[1025] 4100
//     查询  pool 7 × 2048 lane × 4 B = 57344（ppx/ppy/ppj/dd/tmp/msk/hits）
//           row32 8192 + row64 16384 + qcb 3072 + msk 256
//     排序峰值  keys 8192 对 × 8 B = 65536 + dst 65536 = 131072
//   ⇒ 排序阶段从 UB 基址 0 开始（此时坐标/pid 都未装）⇒ 131072 <= 188928 ✓
//   ⇒ 查询阶段 187680 <= 188928 ✓
// ============================================================================
struct RadiusC6Ub {
    static constexpr int NCAP  = 8192;                  // c6 分箱：n < 8192
    static constexpr int CCELL = 1024;                  // G = 32 粗网格（9 邻域约 72 点）
    static constexpr int QCAP  = 512;                   // 本核查询上限
    static constexpr int KWID  = 2048;                  // 查询阶段向量宽度
    static constexpr int PP    = 7;                     // 池平面数
    // 对齐量按字面写死（constexpr 成员函数在类内不能用于其后的初始值）

    static constexpr int oPX  = 0;                              // float px[NCAP]
    static constexpr int oPY  = oPX + NCAP * 4;                 // float py[NCAP]
    static constexpr int oPID = oPY + NCAP * 4;                 // int32 pid[NCAP]
    static constexpr int oCOF = oPID + NCAP * 4;                // int32 cOff[CCELL+1]
    static constexpr int oPOL = 102432;                          // align32(oCOF + 1025*4) = align32(102404)
    static constexpr int oRW3 = oPOL + PP * KWID * 4;           // int32 row32[KWID]
    static constexpr int oRW6 = oRW3 + KWID * 4;                // int64 row64[KWID]
    static constexpr int oQC  = oRW6 + KWID * 8;                // qcb 3 × 256 float
    static constexpr int oMK  = oQC + 3 * 256 * 4;              // 掩码字节
    static constexpr int ubEndC6 = oMK + KWID / 8;
    static constexpr int oSRT   = 0;                            // 排序阶段（与上面时序不重叠）
    static constexpr int srtEnd = oSRT + NCAP * 8 + NCAP * 8;   // keys + dst 各 8192 对

    static_assert(ubEndC6 <= 188928, "v2283 c6 UB: 查询阶段必须 <= 188928");
    static_assert(srtEnd  <= 188928, "v2283 c6 UB: 排序阶段必须 <= 188928");
    static_assert(oPX == 0, "v2283 c6 UB: px 必须在基址 0");
    static_assert(oPY % 32 == 0 && oPID % 32 == 0 && oCOF % 32 == 0 && oPOL % 32 == 0
                  && oRW3 % 32 == 0 && oRW6 % 32 == 0 && oQC % 32 == 0 && oMK % 32 == 0,
                  "v2283 c6 UB: 所有向量基址必须 32 B 对齐");
};
// 本臂**尚未接线**：`RadiusC6UbSort<false>`（排序树 + 查询循环）下一窗补齐；
//   在此之前 c6 仍走 `RadiusCsrUB` 的 kDir 行直写路径（34/34 与 bn=40 14/14 已双证）。
//   ⚠️ 本 struct 只是字节账与常量表，**不含任何可执行逻辑**，接线前它与零收益等价。

'''


def main():
    src = io.open(SRC, encoding='utf-8').read()
    md5 = hashlib.md5(src.encode('utf-8')).hexdigest()
    assert md5 == '1f7dc1a88d490dcbb7f4cbbad4a6c066', 'base md5 变了: ' + md5
    assert src.count(MARK) == 1, 'CORE-END 标记必须唯一'
    out = src.replace(MARK, BLOCK.lstrip('\n') + '\n' + MARK, 1)
    data = out.encode('utf-8')
    assert b'\r\n' not in data, 'CRLF'
    with open(DST, 'wb') as f:
        f.write(data)
    print('V2283 OK bytes=%d lines=%d crlf=%d md5=%s' % (
        len(data), out.count('\n'), data.count(b'\r\n'), hashlib.md5(data).hexdigest()))


if __name__ == '__main__':
    main()
