# -*- coding: utf-8 -*-
"""把 radius_hostsim.py --all 内部生成的那 519 条本地用例**原样导出成 IO 用例文件**。

为什么必须导出：hostsim --all 的用例是 C++ 里的 std::mt19937(20261116) 现场生成的，
Python 侧重写会漂移。这里直接复用 tools/radius_hostsim.py 里的 PRELUDE/DRIVER/HELPER
源文本，只把 DRIVER 里的 check() 换成一个 dump()，于是 rng 消耗顺序与 --all 完全一致。

产物：
    build/check_v211/cases/case000.txt ... case517.txt   （DRIVER 里 check() 覆盖的 518 条）
    build/check_v211/cases/case518.txt                   （题面样例，main() 里不走 check()，手工补）
    build/check_v211/cases/index.tsv
"""
import importlib.util
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "check_v211", "cases")


def load_hostsim():
    p = os.path.join(ROOT, "tools", "radius_hostsim.py")
    spec = importlib.util.spec_from_file_location("radius_hostsim_mod", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DUMP_CPP = r'''
static int g_dump_idx = 0;
static FILE *g_dump_index = 0;
static void radius_dump(const CaseIn &c, const char *tag) {
    char fn[1024];
    snprintf(fn, sizeof(fn), DUMPDIR "/case%03d.txt", g_dump_idx);
    FILE *f = fopen(fn, "wb");
    if (!f) { fprintf(stderr, "dump: cannot open %s\n", fn); exit(3); }
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;
    fprintf(f, "%lld %lld %lld %lld %d %s\n", (long long)c.N, (long long)c.M,
            (long long)c.D, (long long)c.K, (int)c.ign, c.fp16 ? "f16" : "f32");
    fprintf(f, "%a\n", (double)c.r);
    fprintf(f, "%lld %lld\n", (long long)bx, (long long)by);
    for (size_t q = 0; q < c.px.size(); ++q) fprintf(f, "%lld ", (long long)c.px[q]);
    fprintf(f, "\n");
    for (size_t q = 0; q < c.py.size(); ++q) fprintf(f, "%lld ", (long long)c.py[q]);
    fprintf(f, "\n");
    for (size_t t = 0; t < c.xbuf.size(); ++t) fprintf(f, "%02x", (unsigned)c.xbuf[t]);
    fprintf(f, "%s\n", c.xbuf.empty() ? "-" : "");
    for (size_t t = 0; t < c.ybuf.size(); ++t) fprintf(f, "%02x", (unsigned)c.ybuf[t]);
    fprintf(f, "%s\n", c.ybuf.empty() ? "-" : "");
    fclose(f);
    if (!g_dump_index) g_dump_index = fopen(DUMPDIR "/index.tsv", "wb");
    fprintf(g_dump_index, "%d\t%s\t%lld\t%lld\t%lld\t%lld\t%d\t%d\t%a\t%lld\t%lld\n",
            g_dump_idx, tag, (long long)c.N, (long long)c.M, (long long)c.D,
            (long long)c.K, (int)c.ign, (int)c.fp16, (double)c.r,
            (long long)bx, (long long)by);
    fflush(g_dump_index);
    ++g_dump_idx;
}

static void check(const CaseIn &c, const char *tag) {
    radius_dump(c, tag);
    return;
'''


def main():
    hs = load_hostsim()
    os.makedirs(OUT, exist_ok=True)
    for fn in os.listdir(OUT):
        os.remove(os.path.join(OUT, fn))

    core = hs.extract_core(os.path.join(ROOT, "ops", "radius", "v115-suffixlocal",
                                        "op_kernel", "radius.cpp"))
    driver = hs.DRIVER
    marker = "static void check(const CaseIn& c, const char* tag) {"
    if marker not in driver:
        raise SystemExit("DRIVER 里找不到 check() 签名，工具已变，先更新本脚本")
    driver = driver.replace(marker, DUMP_CPP.strip(), 1)
    # 复刻 hostsim.main() 对 DRIVER 的占位符替换（与 --all --seg + RADIUS_POLICY=suffixlocal
    # + RADIUS_BXMODE=1 完全一致），否则 C++ 编不过，且样例那条的 a.seg 也会不同。
    driver = (driver.replace("__G_SEG__", "1")
                    .replace("__G_POLICY__", "16")
                    .replace("__G_CAPR__", "456")
                    .replace("__SEG_ASSIGN__", "a.seg = (a.bx > 1);"))
    for ph in ("__G_SEG__", "__G_POLICY__", "__SEG_ASSIGN__"):
        assert ph not in driver, ph

    src = os.path.join(ROOT, "build", "check_v211", "dump_cases.cpp")
    exe = os.path.join(ROOT, "build", "check_v211", "dump_cases.exe")
    text = hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + driver
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

    ddir = OUT.replace("\\", "/")
    cmd = ["g++", "-O1", "-std=c++17", "-w",
           '-DDUMPDIR="%s"' % ddir, "-o", exe, src]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if p.returncode != 0:
        print(p.stdout[-3000:])
        print(p.stderr[-5000:])
        raise SystemExit("dump 驱动编译失败")
    p = subprocess.run([exe], capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    print("dump 驱动 rc=%d  stdout 尾部:" % p.returncode)
    print("\n".join((p.stdout or "").strip().splitlines()[-4:]))

    n = len([x for x in os.listdir(OUT) if x.startswith("case")])
    print("DRIVER 导出用例数 =", n)

    # 手工补题面样例（main() 里直接 run_kernel，不走 check()）
    xf = struct.pack("<6f", 0.0, 0.0, 1.0, 0.0, 5.0, 5.0)
    yf = struct.pack("<2f", 0.0, 0.0)
    lines = [
        "3 1 2 2 0 f32",
        float(1.5).hex(),
        "1 1",
        "0 3 ",
        "0 1 ",
        xf.hex(),
        yf.hex(),
    ]
    with open(os.path.join(OUT, "case%03d.txt" % n), "w", encoding="utf-8",
              newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(OUT, "index.tsv"), "a", encoding="utf-8",
              newline="\n") as f:
        f.write("%d\t%s\t3\t1\t2\t2\t0\t0\t%s\t1\t1\n" % (n, "statement-sample",
                                                       float(1.5).hex()))
    print("加入题面样例 case%03d ⇒ 总计 %d 条" % (n, n + 1))


if __name__ == "__main__":
    main()
