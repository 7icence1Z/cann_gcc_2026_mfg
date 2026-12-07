# -*- coding: utf-8 -*-
"""Build v1618-qretire：查询退休后收紧组盒。
v1617-eeoracle 已实测 c5 上 h >= k（WA，precision 0.966）。现有代码里收满的查询会在
RadiusCellExact L1533 被 continue 跳过（=已退休），但 RadiusCellGroup 的组盒 lo/hi
（L1621-1632）是从全部 nq 条查询一次算出的，退休后不会收。
盒只决定候选，不决定命中：每条查询都在盒内，所以它的命中必在候选里 ⇒ 收紧盒逐位安全。
唯一变量：每次 flush 之后按「还没收满」的查询重算 lo/hi。"""
import hashlib
import shutil
import sys
from pathlib import Path

R = Path(r"D:\cann_gcc_2026_mfg")
SRC = R / "ops" / "radius" / "v940-c2vec"
DST = R / "ops" / "radius" / "v1618-qretire"
if DST.exists():
    sys.exit("包已存在：" + str(DST))
shutil.copytree(SRC, DST)
K = DST / "op_kernel" / "radius.cpp"
t = K.read_text(encoding="utf-8")

OLD = """            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }
            used=0;"""

NEW = """            // [v1618 · 本包唯一机制] 查询退休后收紧组盒。
            //   收满的查询在 RadiusCellExact 里已被 continue 跳过，但它们仍撑大 lo/hi，
            //   使后续 slab 的候选率按全部 nq 算。盒只筛候选、不筛命中（查询在盒内 ⇒ 命中必在候选内），
            //   所以按「还没收满」的查询重算盒是逐位安全的（与 v839 的 clamp 盒同一超集论证）。
            //   全组退休 ⇒ 直接跳出整个 slab 扫描（等价于原 L1678 的 pending==0 出口，但不需要 512 条同时满）。
            int pend = RadiusCellExact<DD>(a,u,epoch,first,nq,used);
            used=0;
            if (pend <= 0) { break; }
            {
                PipeBarrier<PIPE_ALL>();
                float lo2[3]={}, hi2[3]={};
                int np=0;
                for (int q2=0; q2<nq; ++q2) {
                    if ((int)u.counts.GetValue(q2) >= (int)a.k) { continue; }
                    for (int d2=0; d2<DD; ++d2) {
                        float v2 = u.ys.GetValue(d2*512+q2);
                        v2 = (v2>=-3.402823466e38f && v2<=3.402823466e38f) ? v2 : 0.0f;
                        if (!np || v2<lo2[d2]) { lo2[d2]=v2; }
                        if (!np || v2>hi2[d2]) { hi2[d2]=v2; }
                    }
                    ++np;
                }
                if (np <= 0) { break; }
                for (int d2=0; d2<DD; ++d2) { lo[d2]=lo2[d2]; hi[d2]=hi2[d2]; }
                PipeBarrier<PIPE_ALL>();
            }"""

assert t.count(OLD) == 1, "锚点出现 %d 次" % t.count(OLD)
t = t.replace(OLD, NEW)
K.write_text(t, encoding="utf-8", newline="\n")

print("===== 产物 =====")
for tag, p in (("op_kernel/radius.cpp", K),
               ("op_host/radius.cpp", DST/"op_host"/"radius.cpp"),
               ("op_kernel/radius_tiling.h", DST/"op_kernel"/"radius_tiling.h"),
               ("op_kernel/tiling_key_radius.h", DST/"op_kernel"/"tiling_key_radius.h")):
    b = p.read_bytes()
    print("%-30s %7d B  CRLF=%d  md5 %s" % (tag, len(b), b.count(b"\r\n"), hashlib.md5(b).hexdigest().upper()))
assert K.read_bytes().count(b"\r\n") == 0
print("SELF-CHECK OK")
