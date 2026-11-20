"""Stage two c2 research packages (local only; not in ops/):

  wvu  = v373-ntab + 4-point unrolled v313 probe loops   (single var vs the current baseline)
  wv64 = v367-wrapfloor with WV_NB 1024 -> 64            (single var vs wv1)
"""
import io
import pathlib
import shutil

ROOT = pathlib.Path("build/devlab/pkg")
FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]


def stage(name, src):
    dst = ROOT / name
    if dst.exists():
        shutil.rmtree(dst)
    for rel in FILES:
        p = dst / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((pathlib.Path(src) / rel).read_bytes().replace(b"\r\n", b"\n"))
    return dst


def patch(dst, needle, repl, expect=1):
    p = dst / "op_kernel/radius.cpp"
    t = p.read_bytes().decode("utf-8")
    got = t.count(needle)
    assert got == expect, "%s: needle found %d times (want %d)" % (dst.name, got, expect)
    t = t.replace(needle, repl)
    p.write_bytes(t.encode("utf-8"))
    return len(t)


# ---------------------------------------------------------------- wvu: unroll
COUNT_OLD = """            // 1) 数本批命中数 c（只数不写）
            int64_t c = 0;
            for (int64_t t = xb; t < xbe; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                    if (!(ignSame && t == i)) { ++c; }
                }
            }"""

COUNT_NEW = """            // 1) 数本批命中数 c（只数不写）  [wvu] 4 点展开：本区只读不写，展开是纯等价变换
            int64_t c = 0;
            {
                int64_t t = xb;
                for (; t + 4 <= xbe; t += 4) {
                    const float q0 = RadiusDist2<DD, FP16>(xbase, t + 0, y0, y1, y2);
                    const float q1 = RadiusDist2<DD, FP16>(xbase, t + 1, y0, y1, y2);
                    const float q2 = RadiusDist2<DD, FP16>(xbase, t + 2, y0, y1, y2);
                    const float q3 = RadiusDist2<DD, FP16>(xbase, t + 3, y0, y1, y2);
                    if (q0 <= r2) { if (!(ignSame && (t + 0) == i)) { ++c; } }
                    if (q1 <= r2) { if (!(ignSame && (t + 1) == i)) { ++c; } }
                    if (q2 <= r2) { if (!(ignSame && (t + 2) == i)) { ++c; } }
                    if (q3 <= r2) { if (!(ignSame && (t + 3) == i)) { ++c; } }
                }
                for (; t < xbe; ++t) {
                    if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                        if (!(ignSame && t == i)) { ++c; }
                    }
                }
            }"""

HEAD_OLD = """            // 2) 头：全数组升序，写前 ch 个命中
            for (int64_t t = 0; t < n && cnt < ch; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                    if (!(ignSame && t == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                        ++cnt;
                    }
                }
            }"""

HEAD_NEW = """            // 2) 头：全数组升序，写前 ch 个命中  [wvu] 4 点展开：先发 4 条独立 GM 读链，
            //    再按升序逐个判/写；`t+4<=n` 保证越界绝不发生，写序与逐点版逐槽相同。
            if (ch > 0) {
                int64_t t = 0;
                for (; t + 4 <= n; t += 4) {
                    const float q0 = RadiusDist2<DD, FP16>(xbase, t + 0, y0, y1, y2);
                    const float q1 = RadiusDist2<DD, FP16>(xbase, t + 1, y0, y1, y2);
                    const float q2 = RadiusDist2<DD, FP16>(xbase, t + 2, y0, y1, y2);
                    const float q3 = RadiusDist2<DD, FP16>(xbase, t + 3, y0, y1, y2);
                    if (q0 <= r2 && !(ignSame && (t + 0) == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t + 0, a0, b0, a1, b1);
                        if (++cnt >= ch) { goto wvu_head_done; }
                    }
                    if (q1 <= r2 && !(ignSame && (t + 1) == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t + 1, a0, b0, a1, b1);
                        if (++cnt >= ch) { goto wvu_head_done; }
                    }
                    if (q2 <= r2 && !(ignSame && (t + 2) == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t + 2, a0, b0, a1, b1);
                        if (++cnt >= ch) { goto wvu_head_done; }
                    }
                    if (q3 <= r2 && !(ignSame && (t + 3) == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t + 3, a0, b0, a1, b1);
                        if (++cnt >= ch) { goto wvu_head_done; }
                    }
                }
                for (; t < n && cnt < ch; ++t) {
                    if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                        if (!(ignSame && t == i)) {
                            RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                            ++cnt;
                        }
                    }
                }
            }
        wvu_head_done:;"""

TAIL_OLD = """                for (int64_t t = jb; t < je; ++t) {
                    if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                        if (!(ignSame && t == i)) {
                            RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                            ++cnt;
                            if (cnt == k) { break; }
                        }
                    }
                }"""

TAIL_NEW = """                int64_t t = jb;
                for (; t + 4 <= je; t += 4) {
                    const float q0 = RadiusDist2<DD, FP16>(xbase, t + 0, y0, y1, y2);
                    const float q1 = RadiusDist2<DD, FP16>(xbase, t + 1, y0, y1, y2);
                    const float q2 = RadiusDist2<DD, FP16>(xbase, t + 2, y0, y1, y2);
                    const float q3 = RadiusDist2<DD, FP16>(xbase, t + 3, y0, y1, y2);
                    if (q0 <= r2 && !(ignSame && (t + 0) == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t + 0, a0, b0, a1, b1);
                        if (++cnt >= k) { goto wvu_tail_done; }
                    }
                    if (q1 <= r2 && !(ignSame && (t + 1) == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t + 1, a0, b0, a1, b1);
                        if (++cnt >= k) { goto wvu_tail_done; }
                    }
                    if (q2 <= r2 && !(ignSame && (t + 2) == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t + 2, a0, b0, a1, b1);
                        if (++cnt >= k) { goto wvu_tail_done; }
                    }
                    if (q3 <= r2 && !(ignSame && (t + 3) == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t + 3, a0, b0, a1, b1);
                        if (++cnt >= k) { goto wvu_tail_done; }
                    }
                }
                for (; t < je; ++t) {
                    if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                        if (!(ignSame && t == i)) {
                            RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                            ++cnt;
                            if (cnt == k) { break; }
                        }
                    }
                }"""

TAIL_LABEL_OLD = """                    }
                }
            }
        } else {
        int64_t j = xb;"""
TAIL_LABEL_NEW = """                    }
                }
            }
        wvu_tail_done:;
        } else {
        int64_t j = xb;"""

d = stage("wvu", "ops/radius/v373-ntab")
print("wvu", patch(d, COUNT_OLD, COUNT_NEW), patch(d, HEAD_OLD, HEAD_NEW), patch(d, TAIL_OLD, TAIL_NEW))

# the tail label must sit after the whole `for (pass...)` block, i.e. before `} else {`
p = d / "op_kernel/radius.cpp"
t = p.read_bytes().decode("utf-8")
anchor = """            for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jb = (pass == 0) ? xbe : 0;
                const int64_t je = (pass == 0) ? n : xb;
                int64_t t = jb;"""
assert t.count(anchor) == 1
END = """                for (; t < je; ++t) {
                    if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                        if (!(ignSame && t == i)) {
                            RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                            ++cnt;
                            if (cnt == k) { break; }
                        }
                    }
                }
            }
        } else {"""
assert t.count(END) == 1, t.count(END)
NEWEND = END.replace("""                }
            }
        } else {""", """                }
            }
        wvu_tail_done:;
        } else {""")
t = t.replace(END, NEWEND)
p.write_bytes(t.encode("utf-8"))
print("wvu tail label ok", len(t))

# ---------------------------------------------------------------- wv64
d = stage("wv64", "ops/radius/v367-wrapfloor")
patch(d, "constexpr int64_t WV_NB  = 1024;",
      "constexpr int64_t WV_NB  = 64;   // [A/B wv64] 原 1024：块粒度决定固定开销，c2 的 n 小 ⇒ 64 点块")
print("wv64 ok")
