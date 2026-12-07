# -*- coding: utf-8 -*-
"""lay2 = lay.py (the sibling's generic layout instrumenter, imported read-only) + four extra probes
that the lchain admission question needs:

    al    每块点数（64 对齐）       -> AL_MAX, BLK (块数)
    nq    本块服务的查询数          -> NQ_MAX
    nf    每帧实际交错宽度          -> NF_H[0..4]  (nf==0 的帧被 continue 跳过，另计)
    capAl = min(2048/al, Lmax)      -> CAP_MAX, NOLCHAIN (capAl<=1 的帧数)

Everything the base instrumenter does (ubBase/ubEnd/wEnd/wslot/Lmax/perQF + mechanism counters) is kept.
"""
import io
import lay

EXTRA_GLOBALS = (
    "static unsigned AL_MAX=0, NQ_MAX=0, CAP_MAX=0, BLK=0, FRM=0, FRM1=0;\n"
    "static unsigned NF_H[5]={0,0,0,0,0};\n"
    "#define LAY_AL(v)  do{ ++BLK; if((unsigned)(v)>AL_MAX) AL_MAX=(unsigned)(v);}while(0)\n"
    "#define LAY_NQ(v)  do{ if((unsigned)(v)>NQ_MAX) NQ_MAX=(unsigned)(v);}while(0)\n"
    "#define LAY_CAP(v) do{ if((unsigned)(v)>CAP_MAX) CAP_MAX=(unsigned)(v);}while(0)\n"
    "#define LAY_NF(v)  do{ unsigned _n=(unsigned)(v); ++FRM; if(_n<=1) ++FRM1;"
    " if(_n<5) ++NF_H[_n]; }while(0)\n")

PRINTER2 = r'''
#include <cstdio>
static struct LRep2 { ~LRep2() {
  fprintf(stderr, "LAY ubBase=%u ubEnd=%u wEnd=%u wslotMin=%u Lmax=%u perQF=%u rowOK=%lld rowAll=%lld "
                  "hoistGate=%lld hoistGateSeg=%lld lchainSeg=%lld gmsk=%lld "
                  "alMax=%u blk=%u nqMax=%u capMax=%u frm=%u frm1=%u nf1=%u nf2=%u nf3=%u nf4=%u\n",
          LAY_UBB, LAY_UB, LAY_W, LAY_WS, LAY_LMAX, LAY_PQF, ROWOK, ROWALL, HGATE, HSEG, LSEG, GMSK,
          AL_MAX, BLK, NQ_MAX, CAP_MAX, FRM, FRM1, NF_H[1], NF_H[2], NF_H[3], NF_H[4]); } } g_lrep2;
'''


def _ins(lines, pred, code, tag):
    hit = [i for i, l in enumerate(lines) if pred(l)]
    if len(hit) != 1:
        return False
    lines[hit[0] + 1:hit[0] + 1] = code
    return True


def instrument(src):
    inst, done = lay.instrument(src)
    lines = inst.split("\n")
    d2 = {}
    d2["al"] = _ins(lines, lambda l: l.strip().startswith(
        "const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);"),
        ["        { LAY_AL(al); LAY_NQ(nq); }"], "al")
    d2["capAl"] = _ins(lines, lambda l: l.strip().startswith(
        "if (capAl > (int32_t)Lmax) { capAl = (int32_t)Lmax; }"),
        ["                    { LAY_CAP(capAl); }"], "capAl")
    d2["nf"] = _ins(lines, lambda l: l.strip().startswith("if (nf == 0) { continue; }"),
                    ["                    { LAY_NF(nf); }"], "nf")
    done.update(d2)
    return "\n".join(lines), done


GLOBALS = lay.GLOBALS + "\n" + EXTRA_GLOBALS
PRINTER = PRINTER2
