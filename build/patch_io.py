# -*- coding: utf-8 -*-
"""给 tools/radius_hostsim.py 加 IO 模式（用例文件 -> 跑 kernel 核心 -> dump 输出）。

为什么：现有 DRIVER 里那个 ref_run() 是"我自己写的参考"，它绿只说明 kernel 与我的假设自洽，
对"题面语义是什么"零信息。改成 Python 侧用独立 numpy 参考（tools/radius_ref.py）比对之后，
kernel 只负责"读用例 → 输出"，比对全部在 Python 里做，语义矩阵就能一炮一格地测。

手法：DRIVER 是 raw string，`int main(` 只有一处；把它之后切掉，接上 IO_MAIN，
其余（CaseIn / run_kernel / canary）全部复用，不重写。
"""
import io
import sys

P = "tools/radius_hostsim.py"
s = io.open(P, encoding="utf-8").read()
orig = s
hits = []


def sub1(old, new, tag):
    global s
    n = s.count(old)
    if n != 1:
        print("FAIL %s: 命中 %d 次（要求 1）" % (tag, n))
        sys.exit(1)
    s = s.replace(old, new)
    hits.append(tag)


# ---- R1: run_kernel 里给 IO 模式一个确定的语义入口 ----
sub1(
    "        __SEG_ASSIGN__\n        a.x = xp; a.y = yp; a.px = px; a.py = py;",
    "        __SEG_ASSIGN__\n"
    "#ifdef RADIUS_IOMODE\n"
    "        // [IO 模式] 与 op_host/radius.cpp 的 SetTiling 逐字段对齐：\n"
    "        //   ignSame = 属性原值；seg = (bx > 1)（v115 的 L275）。\n"
    "        a.ignSame = c.ign;\n"
    "        a.seg = (a.bx > 1);\n"
    "#endif\n"
    "        a.x = xp; a.y = yp; a.px = px; a.py = py;",
    "R1-igmode",
)

# ---- R2: IO_MAIN（C++），放在 def run 之前 ----
IO_MAIN = r'''IO_MAIN = r"""
// ===== 用例文件 IO 驱动（--io-case）=====
// 文件格式（与 tools/radius_ref.py 严格一致）：
//   line1: N M D K IGN DTYPE
//   line2: R_HEX                 (float.hex()，C 端 strtod 能读十六进制浮点)
//   line3: BX BY
//   line4: ptr_x[0..BX]
//   line5: ptr_y[0..BY]
//   line6: X_HEX                 (原始小端字节的连续十六进制)
//   line7: Y_HEX
// 输出：line1 = E，line2 = row0 共 E 个，line3 = row1 共 E 个。
static std::string io_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s <case.txt> [out.txt] [bn]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        fprintf(stderr, "打不开用例文件: %s\n", argv[1]);
        return 2;
    }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = io_tok(f);
        if (tok.empty()) {
            fprintf(stderr, "用例文件在第 %d 个 token 处截断\n", i + 1);
            fclose(f);
            return 2;
        }
        t.push_back(tok);
    }
    CaseIn c;
    c.N = atoll(t[0].c_str());
    c.M = atoll(t[1].c_str());
    c.D = atoll(t[2].c_str());
    c.K = atoll(t[3].c_str());
    c.ign = (atoll(t[4].c_str()) != 0);
    c.fp16 = (t[5] == "f16");
    c.r = (float)strtod(t[6].c_str(), nullptr);
    const int64_t bx = atoll(t[7].c_str());
    const int64_t by = atoll(t[8].c_str());
    c.px.resize((size_t)bx + 1);
    for (int64_t i = 0; i <= bx; ++i) c.px[(size_t)i] = atoll(io_tok(f).c_str());
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) c.py[(size_t)i] = atoll(io_tok(f).c_str());
    const std::string shx = io_tok(f);
    const std::string shy = io_tok(f);
    c.xbuf = io_unhex(shx);
    c.ybuf = io_unhex(shy);
    c.B = bx;
    fclose(f);

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz) {
        fprintf(stderr, "x 字节数 %lld != N*D*isz %lld\n", (long long)c.xbuf.size(),
                (long long)(c.N * c.D * isz));
        return 2;
    }
    if ((int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "y 字节数 %lld != M*D*isz %lld\n", (long long)c.ybuf.size(),
                (long long)(c.M * c.D * isz));
        return 2;
    }

    int64_t bn = (argc > 3) ? atoll(argv[3]) : 1;
    if (bn < 1) bn = 1;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) run_kernel<3, true>(c, out, bn);
        else        run_kernel<3, false>(c, out, bn);
    } else if (c.D == 2) {
        if (c.fp16) run_kernel<2, true>(c, out, bn);
        else        run_kernel<2, false>(c, out, bn);
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }

    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(),
                (long long)(2 * E));
        return 2;
    }
    FILE *o = (argc > 2) ? fopen(argv[2], "wb") : stdout;
    if (!o) {
        fprintf(stderr, "打不开输出文件: %s\n", argv[2]);
        return 2;
    }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) fprintf(o, "%lld ", (long long)out[(size_t)i]);
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) fprintf(o, "%lld ", (long long)out[(size_t)(E + i)]);
    fprintf(o, "\n");
    if (o != stdout) fclose(o);
    if (g_fail) {
        fprintf(stderr, "g_fail=%d（canary 越界或漏写）\n", g_fail);
        return 1;
    }
    return 0;
}
"""


'''
sub1("def run(cmd, **kw):", IO_MAIN + "def run(cmd, **kw):", "R2-iomain")

# ---- R3: 新增 CLI ----
sub1(
    "    ap.add_argument('--kernel', default=None,\n"
    "                    help='要抽 CORE 段的 kernel 源文件 (默认 v01)')\n"
    "    a = ap.parse_args()",
    "    ap.add_argument('--kernel', default=None,\n"
    "                    help='要抽 CORE 段的 kernel 源文件 (默认 v01)')\n"
    "    ap.add_argument('--io-case', default=None,\n"
    "                    help='IO 模式：读用例文件跑 kernel 核心并写输出（格式见 tools/radius_ref.py）')\n"
    "    ap.add_argument('--io-out', default=None,\n"
    "                    help='IO 模式的输出文件；省略则打到 stdout')\n"
    "    ap.add_argument('--io-bn', type=int, default=1,\n"
    "                    help='IO 模式模拟的核数（默认 1）')\n"
    "    a = ap.parse_args()",
    "R3-cli",
)

# ---- R4: IO 分支 ----
sub1(
    "    gxx = 'g++'\n    rc = 0\n\n    if do_half:",
    "    gxx = 'g++'\n    rc = 0\n"
    "\n"
    "    if a.io_case:\n"
    "        src = os.path.join(BUILD, 'radius_io.cpp')\n"
    "        exe = os.path.join(BUILD, 'radius_io.exe')\n"
    "        core = extract_core(KERNEL)\n"
    "        cut = DRIVER.index('int main(')\n"
    "        io_src = PRELUDE + HELPER + HALF_REF + core + DRIVER[:cut] + IO_MAIN\n"
    "        with open(src, 'w', encoding='utf-8') as f:\n"
    "            f.write(io_src)\n"
    "        p = run([gxx, '-O1', '-std=c++17', '-w', '-DRADIUS_IOMODE', '-o', exe, src])\n"
    "        if p.returncode != 0:\n"
    "            print('IO 编译失败:\\n' + (p.stderr or '')[:6000] + (p.stdout or '')[:2000])\n"
    "            return 2\n"
    "        cmd = [exe, os.path.abspath(a.io_case)]\n"
    "        if a.io_out:\n"
    "            cmd.append(os.path.abspath(a.io_out))\n"
    "        cmd.append(str(a.io_bn))\n"
    "        p = run(cmd)\n"
    "        if p.returncode != 0:\n"
    "            print('IO 运行失败 rc=%d' % p.returncode)\n"
    "            print((p.stderr or '')[-4000:])\n"
    "            rc = 1\n"
    "        elif not a.io_out:\n"
    "            print(p.stdout, end='')\n"
    "        else:\n"
    "            print('IO ok: %s -> %s' % (a.io_case, a.io_out))\n"
    "        if a.keep:\n"
    "            print('保留: %s' % src)\n"
    "        else:\n"
    "            for fn in (src, exe):\n"
    "                try:\n"
    "                    os.remove(fn)\n"
    "                except OSError:\n"
    "                    pass\n"
    "        return rc\n"
    "\n"
    "    if do_half:",
    "R4-io-branch",
)

io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("OK 补丁：%s" % ", ".join(hits))
print("原 %d 字节 -> 新 %d 字节（+%d）" % (len(orig.encode("utf-8")), len(s.encode("utf-8")),
                                            len(s.encode("utf-8")) - len(orig.encode("utf-8"))))
