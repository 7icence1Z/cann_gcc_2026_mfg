# -*- coding: utf-8 -*-
# v992-probe-cellpingpong : 从 v940-c2vec 生成
#   ① 删 u.term（桶内 d>=1 的临时改指 u.work，原地 Sub/Mul，同 op 数、逐位同值）
#   ② DD=2 且非 fp16 时 dist 挪进 packed(2) 死窗（[72K,88K)），把 [104K,136K) 腾成两格 16 KiB raw 槽
#   ③ 装载改乒乓：上一轮发射 slab i+1，下一轮 WaitFlag 后再 Gather
import io, os, shutil, hashlib

REPO = os.path.abspath('./')
SRC = os.path.join(REPO, 'ops', 'radius', 'v940-c2vec')
DST = os.path.join(REPO, 'ops', 'radius', 'v992-probe-cellpingpong')
BASE_MD5 = '3FDCDA816CE866E4E122719D2524F237'

base = io.open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), 'r', encoding='utf-8', newline='').read()
assert hashlib.md5(base.encode('utf-8')).hexdigest().upper() == BASE_MD5
assert '\r' not in base
t = base

def rep(old, new, cnt=1):
    global t
    assert t.count(old) == cnt, (t.count(old), old[:70])
    t = t.replace(old, new)

# ---------- ① 结构体：term 删除 + dist 改可重定位访问器 + 第二格 raw2 ----------
rep("    LocalTensor<float> dist{TPosition::VECCALC, 104*1024, capacity};\n"
    "    LocalTensor<float> term{TPosition::VECCALC, 120*1024, capacity};",
    "    // [v992] dist 基址可重定位：DD=2 且非 fp16 时改 72*1024（packed(2) 死窗，DD<=2 从不使用），\n"
    "    //   从而把 [104K,136K) 腾成两格 16 KiB 的 raw 乒乓槽；其余实参与 v940 逐字节同布局。\n"
    "    int distOff = 104*1024;\n"
    "    __aicore__ inline LocalTensor<float> distT() {\n"
    "        return LocalTensor<float>(TPosition::VECCALC, distOff, capacity);\n"
    "    }\n"
    "    // [v992] term 删除：桶内 d>=1 的临时改指 work（Sub/Mul 原地，op 数与舍入序均不变）\n"
    "    LocalTensor<float> raw2{TPosition::VECCALC, 120*1024, 2*slab};")

# ---------- ② 两处 u.dist 改成局部 dist ----------
rep("            auto v = d ? u.term : u.dist;",
    "            auto v = d ? u.work : dist;   // [v992] 原 u.term：原地 Sub/Mul，逐位同值", 2)
rep("if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }",
    "if (d) { Add(dist,dist,v,al); PipeBarrier<PIPE_V>(); }")
rep("            if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,v,al); }\n"
    "            else   { Mul(u.dist,u.work,u.work,al); }",
    "            if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(dist,dist,v,al); }\n"
    "            else   { Mul(dist,u.work,u.work,al); }")
rep("        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);",
    "        CompareScalar(u.mask,dist,a.r2,CMPMODE::LE,al);", 2)

# ---------- ③ 装载发射器（只发射、不等待） ----------
rep("template<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup(",
    "// [v992] 乒乓发射：只下 DMA 并 SetFlag，不等待；等待放在使用它的那一轮（Gather 之前）。\n"
    "template<int DD>\n"
    "__aicore__ inline void RadiusCellIssue(RadiusCellUB &u, __gm__ uint8_t *base,\n"
    "                                      int64_t start, int len, int slot, int ev) {\n"
    "    GlobalTensor<float> gm;\n"
    "    gm.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(base));\n"
    "    int bulk = len & ~7;\n"
    "    if (slot) { DataCopy(u.raw2, gm[start*DD], bulk*DD); }\n"
    "    else      { DataCopy(u.raw,  gm[start*DD], bulk*DD); }\n"
    "    SetFlag<HardEvent::MTE2_V>(ev);\n"
    "}\n"
    "\n"
    "template<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup(")

# ---------- ④ Group 的 slab 循环改乒乓 ----------
rep("""    int used=0;
    for (int st=0; st<a.n; st+=u.slab) {
        int len = a.n-st < u.slab ? (int)(a.n-st) : u.slab;
        int al = (len+63)&~63;
        RadiusCellLoad<DD,FP16>(u,a.x,st,len);""",
    """    int used=0;
    auto dist = u.distT();
    // [v992] 唯一性能变量：装载乒乓。DD=2 且非 fp16 才走（fp16 的 halves 缓冲与第二格重叠）。
    const bool pp = (DD == 2 && !FP16);
    int pend = -1;
    if (pp) {
        int l0 = a.n < (int64_t)u.slab ? (int)a.n : u.slab;
        RadiusCellIssue<DD>(u, a.x, 0, l0, 0, 0);
        pend = 0;
    }
    for (int st=0; st<a.n; st+=u.slab) {
        int len = a.n-st < u.slab ? (int)(a.n-st) : u.slab;
        int al = (len+63)&~63;
        if (pp) {
            int bulk = len & ~7;
            int buf  = (int)(st / u.slab) & 1;
            WaitFlag<HardEvent::MTE2_V>(buf);
            pend = -1;
            int64_t nst = (int64_t)st + u.slab;
            if (nst < a.n) {
                int nl = a.n-nst < (int64_t)u.slab ? (int)(a.n-nst) : u.slab;
                RadiusCellIssue<DD>(u, a.x, nst, nl, 1-buf, 1-buf);
                pend = 1-buf;
            }
            for (int d=0; d<DD; ++d) {
                if (buf) { Gather(u.plane(d), u.raw2, u.stride, 4u*d, (uint32_t)bulk); }
                else     { Gather(u.plane(d), u.raw,  u.stride, 4u*d, (uint32_t)bulk); }
            }
            PipeBarrier<PIPE_ALL>();
            for (int j=bulk; j<len; ++j) {
                float p[3];
                RadiusLoadPoint<DD,FP16>(a.x, st+j, p[0], p[1], p[2]);
                for (int d=0; d<DD; ++d) { u.plane(d).SetValue(j, p[d]); }
            }
            if (bulk != len) { PipeBarrier<PIPE_ALL>(); }
        } else {
            RadiusCellLoad<DD,FP16>(u,a.x,st,len);
        }""")

# ---------- ⑤ Exact 里也拿一次 dist ----------
rep("""    const int al = (used+63)&~63;
    int pending = 0;""",
    """    const int al = (used+63)&~63;
    int pending = 0;
    auto dist = u.distT();   // [v992] 基址可重定位（布局见 RadiusCellUB）""")

# ---------- ⑥ break 前排空在飞的装载 ----------
rep("""            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }""",
    """            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) {
                if (pend >= 0) { WaitFlag<HardEvent::MTE2_V>(pend); pend = -1; }
                break;
            }""")

# ---------- ⑦ 调用点设定 dist 基址 ----------
rep("    RadiusCellUB u;",
    "    RadiusCellUB u;\n"
    "    // [v992] DD=2 且非 fp16 时把 dist 移到 packed(2) 死窗，腾出两格 raw 乒乓槽\n"
    "    if (DD == 2 && !FP16) { u.distOff = 72*1024; }")

assert '\r' not in t
bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad

assert not os.path.exists(DST), DST
shutil.copytree(SRC, DST)
io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n').write(t)
b = io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'rb').read()
print('bytes', len(b), 'delta', len(b) - len(base.encode('utf-8')), 'md5', hashlib.md5(b).hexdigest().upper())
