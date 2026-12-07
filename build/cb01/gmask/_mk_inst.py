# -*- coding: utf-8 -*-
"""生成 [v1460-gmask] 的插桩副本（**只写 build/cb01/gmask/**，交付包一个字节都不碰）。

产物：
  build/cb01/gmask/shim_inst.h        = shim2dt.h + GatherMask 逐次记账 + 解交错调用点记账 + 退出 dump
  build/cb01/gmask/pkg/kern_inst.cpp  = 交付内核 + 插桩（只加计数，不改任何语义）
  build/cb01/gmask/pkg/kern_neg.cpp   = kern_inst + 一处「翻转首掩码位」（负对照）

为什么用字节级替换：源是纯 LF，Python 文本模式的 universal-newline 会把 \\r 也当换行；
  这里 open(...,'rb') 后按 b'\\n' 处理，并先断言 CR==0。每个锚点必须**命中恰好一次**。
用法：python -B build\\cb01\\gmask\\_mk_inst.py
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SHIM_SRC = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
KERN = os.path.join(ROOT, 'ops', 'radius', 'v1460-gmask', 'op_kernel', 'radius.cpp')
PKG = os.path.join(HERE, 'pkg')

TAG = '// [v1460 插桩]'


def rd(p):
    with open(p, 'rb') as f:
        b = f.read()
    if b.count(b'\r') != 0:
        raise SystemExit('源不是纯 LF：%s  CR=%d' % (p, b.count(b'\r')))
    return b


def once(b, old, new, tag):
    k = b.count(old)
    if k != 1:
        raise SystemExit('锚点 %s 命中 %d 次（要求 1）' % (tag, k))
    return b.replace(old, new)


DECL_HEAD = TAG + ''' 仅本副本存在：交付内核没有任何插桩 =====
static const int SHIM_INST_MAX = 8192;
static long long g_inst_cnt = 0;                 // GatherMask 调用数（含压实与解交错）
static long long g_inst_cal[SHIM_INST_MAX];      // 每次的 calCount（第 5 参）
static long long g_inst_sel[SHIM_INST_MAX];      // 每次的出参 rsvdCnt
static long long g_inst_moff[SHIM_INST_MAX];     // 每次掩码张量在伪 UB 里的字节偏移
static long long g_inst_mw0[SHIM_INST_MAX];      // 掩码首字（32 位）
static long long g_inst_mw1[SHIM_INST_MAX];      // 掩码第二字
static long long g_inst_pc[SHIM_INST_MAX];       // 覆盖窗口 [0,cal) 的置位数
static long long g_inst_msk_off = -1;            // 解交错掩码槽 oMSK
static long long g_inst_nwtot = -1;              // 每张掩码的字数
static long long g_inst_dl = 0;                  // 解交错调用数（由内核插桩点记账）
static long long g_inst_dl_cal[SHIM_INST_MAX];
static long long g_inst_dl_sel[SHIM_INST_MAX];
static long long g_inst_dl_nvu[SHIM_INST_MAX];
static long long g_inst_dl_tag[SHIM_INST_MAX];   // (pl<<40) | (NB<<20) | DD
static long long g_inst_blk = 0;                 // 进入的 (chunk, nbase) 块数
static long long g_inst_blk_nvu[SHIM_INST_MAX];
static long long g_inst_blk_tag[SHIM_INST_MAX];  // (NB<<20) | DD
static inline void ShimInstRec(int pl, long long cal, long long sel, long long nvu,
                               long long nb, long long dd) {
    if (g_inst_dl >= SHIM_INST_MAX) { return; }
    g_inst_dl_cal[g_inst_dl] = cal;
    g_inst_dl_sel[g_inst_dl] = sel;
    g_inst_dl_nvu[g_inst_dl] = nvu;
    g_inst_dl_tag[g_inst_dl] = ((long long)pl << 40) | (nb << 20) | dd;
    ++g_inst_dl;
}
static inline void ShimInstBlk(long long nvu, long long nb, long long dd) {
    if (g_inst_blk >= SHIM_INST_MAX) { return; }
    g_inst_blk_nvu[g_inst_blk] = nvu;
    g_inst_blk_tag[g_inst_blk] = (nb << 20) | dd;
    ++g_inst_blk;
}
'''

REC = '''    selectCnt = (uint64_t)w;
    {
        const long long off = (long long)((const unsigned char *)mask.p - (const unsigned char *)g_vec_ub);
        const long long mo = g_inst_msk_off, nw = g_inst_nwtot;
        // 只记「解交错掩码槽」的调用：压实(L1277) 一次查询一发，ign 大 case 能到 3e4 发，
        //   全记会把 8192 条的槽冲爆（吃过一次：掩码字节证据被截断成 26 条）。
        const bool keep = (mo >= 0) && (nw > 0) && (off >= mo) && (off < mo + 4 * nw * 4);
        if (keep && g_inst_cnt < SHIM_INST_MAX) {
            long long pc = 0;
            for (uint32_t q = 0; q < ((calCount + 31u) >> 5); ++q) { pc += (long long)__builtin_popcount(mw[q]); }
            g_inst_cal[g_inst_cnt]  = (long long)calCount;
            g_inst_sel[g_inst_cnt]  = (long long)w;
            g_inst_moff[g_inst_cnt] = off;
            g_inst_mw0[g_inst_cnt]  = (long long)(mw[0] & 0xffffffffu);
            g_inst_mw1[g_inst_cnt]  = (long long)(mw[1] & 0xffffffffu);
            g_inst_pc[g_inst_cnt]   = pc;
            ++g_inst_cnt;
        }
    }
}'''

DUMP = '''
// ===== [v1460 插桩] 进程退出时把计数器打到 stderr =====
//   ab.run() 把子进程 stderr 原样返回，所以不用改驱动。
#include <cstdio>
struct ShimInstDump {
    ~ShimInstDump() {
        std::fprintf(stderr, "[INST] set=%lld get=%lld vec=%lld gmsk=%lld cmp=%lld dlgm=%lld dl=%lld blk=%lld mskoff=%lld nwtot=%lld\\n",
                     AscendC::g_n_set, AscendC::g_n_get, AscendC::g_n_vec, AscendC::g_n_gmsk,
                     AscendC::g_n_cmp, AscendC::g_inst_cnt, AscendC::g_inst_dl, AscendC::g_inst_blk,
                     AscendC::g_inst_msk_off, AscendC::g_inst_nwtot);
        for (long long i = 0; i < AscendC::g_inst_cnt; ++i) {
            std::fprintf(stderr, "[GM] i=%lld cal=%lld sel=%lld moff=%lld mw0=%08llx mw1=%08llx pc=%lld\\n",
                         i, AscendC::g_inst_cal[i], AscendC::g_inst_sel[i], AscendC::g_inst_moff[i],
                         AscendC::g_inst_mw0[i], AscendC::g_inst_mw1[i], AscendC::g_inst_pc[i]);
        }
        for (long long i = 0; i < AscendC::g_inst_dl; ++i) {
            std::fprintf(stderr, "[DL] i=%lld pl=%lld nb=%lld dd=%lld cal=%lld sel=%lld nvu=%lld\\n",
                         i, (AscendC::g_inst_dl_tag[i] >> 40) & 0xfff,
                         (AscendC::g_inst_dl_tag[i] >> 20) & 0xfffff, AscendC::g_inst_dl_tag[i] & 0xfffff,
                         AscendC::g_inst_dl_cal[i], AscendC::g_inst_dl_sel[i], AscendC::g_inst_dl_nvu[i]);
        }
        for (long long i = 0; i < AscendC::g_inst_blk; ++i) {
            std::fprintf(stderr, "[BLK] i=%lld nb=%lld dd=%lld nvu=%lld\\n", i,
                         (AscendC::g_inst_blk_tag[i] >> 20) & 0xfffff,
                         AscendC::g_inst_blk_tag[i] & 0xfffff, AscendC::g_inst_blk_nvu[i]);
        }
    }
};
static ShimInstDump g_inst_dump_obj;
'''


def main():
    os.makedirs(PKG, exist_ok=True)

    # ---------------- 1) 插桩 shim ----------------
    shim = rd(SHIM_SRC)
    anchor_name = '// 位压缩：'.encode('utf-8')
    shim = once(shim, anchor_name, DECL_HEAD.encode('utf-8') + anchor_name, 'decl')
    shim = once(shim, b'    selectCnt = (uint64_t)w;\n}', REC.encode('utf-8'), 'rec')
    shim += DUMP.encode('utf-8')
    with io.open(os.path.join(HERE, 'shim_inst.h'), 'wb') as f:
        f.write(shim)
    print('写出 shim_inst.h  %d B' % len(shim))

    # ---------------- 2) 插桩内核 ----------------
    kern = rd(KERN)
    with io.open(os.path.join(PKG, 'kern_deliv.cpp'), 'wb') as f:
        f.write(kern)

    # 2a) 记下掩码槽位置与每张掩码字数
    k = once(kern,
             b'        const uint32_t sl = (uint32_t)((DD == 3) ? 24u : 8u);\n',
             ('        g_inst_msk_off = (long long)oMSK; g_inst_nwtot = (long long)nwtot;  %s 记账\n'
              % TAG).encode('utf-8')
             + b'        const uint32_t sl = (uint32_t)((DD == 3) ? 24u : 8u);\n',
             'mskoff')

    # 2b) 每个 (chunk,nbase) 块记 nvu
    k = once(k,
             b'            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar \xe8\xa6\x81 64 \xe5\xaf\xb9\xe9\xbd\x90\n',
             b'            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar \xe8\xa6\x81 64 \xe5\xaf\xb9\xe9\xbd\x90\n'
             + ('            ShimInstBlk((long long)nvu, (long long)NB, (long long)DD);  %s\n'
                % TAG).encode('utf-8'),
             'blk')

    # 2c) 三处解交错调用后各记一条（pl = 0/1/2）
    for pl, anchor in ((0, b'                           pmsk.ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);\n'),
                       (1, b'                           pmsk[nwtot].ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);\n'),
                       (2, b'                               {1, 1, 0, 0}, rsv);\n')):
        line = ('                ShimInstRec(%d, (long long)nacnt, (long long)rsv, (long long)nvu, '
                '(long long)NB, (long long)DD);  %s\n' % (pl, TAG)).encode('utf-8')
        k = once(k, anchor, anchor + line, 'dl%d' % pl)

    with io.open(os.path.join(PKG, 'kern_inst.cpp'), 'wb') as f:
        f.write(k)
    print('写出 pkg/kern_inst.cpp   %d B  (+%d)' % (len(k), len(k) - len(kern)))

    # ---------------- 3) 负对照 = 插桩内核 + 翻转首掩码位 ----------------
    a1 = b'                pm.SetValue(k, (j == 0u) ? v0 : ((j == 1u) ? v1 : v2));\n'
    a2 = b'            }\n'
    a3 = b'            uint32_t filled = sl;'
    anchor = a1 + a2 + a3
    neg = (a1 + a2
           + ('            if (pl == 0u) { pm.SetValue(0u, (int32_t)((uint32_t)v0 ^ 1u)); }  '
              '%s 负对照：翻转首掩码位\n' % TAG).encode('utf-8')
           + a3)
    kn = once(k, anchor, neg, 'neg')
    with io.open(os.path.join(PKG, 'kern_neg.cpp'), 'wb') as f:
        f.write(kn)
    print('写出 pkg/kern_neg.cpp    %d B  (+%d)' % (len(kn), len(kn) - len(k)))
    return 0


sys.exit(main())
