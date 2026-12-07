# -*- coding: utf-8 -*-
"""T105 · c6 逐阶段标量账差分（`RadiusGlobalCSR` S1..S6 + 逐行 GetValue/SetValue 归因）。

本机 shim 无时间 ⇒ 用**执行计数 × 价格律**（OPLAW §2：UB 标量 7.4 cycle、GM 标量读 73、
屏障 1.04、DMA ~30、向量 64.6+0.036L、1.6 GHz）做结构成本归因。

做法（不改任何包）：
  1. `ab.SIM.extract_core()` 抽内核 → 在**生成的 TU** 里注入 `STAGE_SNAP(...)`；
     锚点 = `RadiusGlobalCSR` 体内的 `syncAll();   // #1/#1b/#2/#2b/#3/#4/#5/#6`。
  2. 把 shim 的 `GetValue/SetValue` 加一个 `int _ln = __builtin_LINE()` 形参
     ⇒ 默认实参在**调用点**求值 ⇒ 得到**精确到源行**的 Get/Set 归属。
  3. 形状：`k=17, n=8192, m=12288 & 24576, bn=40`（c6 推定形状），dtype=f32、D=2、r=0.126。

用法：
    python -X utf8 -B build/v2319_c6stage.py                 # 全部 4 个用例
    python -X utf8 -B build/v2319_c6stage.py --top 25        # 逐行表取前 25
    python -X utf8 -B build/v2319_c6stage.py --pkg v2265-c5-postS-ign

纪律：只读包源码；产物只写 `build/v2319_stage_out/`；**不提交平台**。
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = r"D:\cann_gcc_2026_mfg"
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location("rs", os.path.join(ROOT, "build", "v2202_suite", "run_suite.py"))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

PKG = "v2265-c5-postS-ign"
for i, a in enumerate(sys.argv):
    if a == "--pkg":
        PKG = sys.argv[i + 1]
TOP = 20
for i, a in enumerate(sys.argv):
    if a == "--top":
        TOP = int(sys.argv[i + 1])
SRC = os.path.join(ROOT, "ops", "radius", PKG, "op_kernel", "radius.cpp")
for i, a in enumerate(sys.argv):
    if a == "--src":
        SRC = sys.argv[i + 1]
ALDIAG = 0
for i, a in enumerate(sys.argv):
    if a == "--aldiag":
        ALDIAG = 1

OUT = os.path.join(ROOT, "build", "v2319_stage_out", PKG)
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- 计数器
KEYS = ["bar", "dc", "get", "set", "vec", "gath", "dcc", "sf", "wait", "gm", "cmp", "gmsk", "cvi", "put",
        "emget", "emset", "lane", "db", "pdb"]
PRICE = {"bar": 1.04, "dc": 0.036, "get": 7.4, "set": 7.4, "vec": 64.6, "gath": 64.6,
         "dcc": 30.0, "sf": 1.04, "wait": 1.04, "gm": 73.0, "cmp": 64.6, "gmsk": 64.6,
         "cvi": 64.6, "put": 30.0, "emget": 0.0, "emset": 0.0, "lane": 0.036, "db": 0.0,
         "pdb": 0.0}
NC = len(KEYS)          # 19

STAGE_MACRO = r'''
static long long g_prev[%d] = {0};
static long long g_acc[32][%d] = {{0}};
static long long g_diag[8] = {0};
static int g_seen = 0;
#define STAGE_SNAP(ix, tag) do { \
    { long long _v[%d] = {AscendC::g_n_bar, AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, \
        AscendC::g_n_vec, AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait, \
        AscendC::g_n_get_gm, AscendC::g_n_cmp, AscendC::g_n_gmsk, AscendC::g_n_cvi, AscendC::g_n_put, \
        AscendC::g_emul_get, AscendC::g_emul_set, AscendC::g_lane, AscendC::g_db, AscendC::g_put_db}; \
      for (int _i = 0; _i < %d; ++_i) { g_acc[(ix)][_i] += _v[_i] - g_prev[_i]; g_prev[_i] = _v[_i]; } \
      if ((ix) + 1 > g_seen) g_seen = (ix) + 1; (void)tag; } } while (0)
''' % (NC, NC, NC, NC)

LINE_DUMP = r'''
namespace { struct LineDump { ~LineDump() {
  for (int i = 0; i < 40000; ++i) {
    if (AscendC::g_line_get[i] || AscendC::g_line_set[i])
      fprintf(stderr, "@@L %d %lld %lld\n", i, AscendC::g_line_get[i], AscendC::g_line_set[i]);
    if (AscendC::g_line_gd[i])
      fprintf(stderr, "@@R %d %lld %lld\n", i, AscendC::g_line_gd[i], AscendC::g_line_gdb[i]);
    if (AscendC::g_line_put[i])
      fprintf(stderr, "@@W %d %lld %lld\n", i, AscendC::g_line_put[i], AscendC::g_line_pdb[i]);
  }
} } g_lineDump; }
'''

STAGE_DUMP = r'''
namespace { struct StageDump { ~StageDump() {
  for (int s = 0; s < g_seen; ++s) {
    fprintf(stderr, "@@S %d", s);
    for (int i = 0; i < ''' + str(NC) + r'''; ++i) fprintf(stderr, " %lld", g_acc[s][i]);
    fprintf(stderr, "\n");
  }
  fprintf(stderr, "@@D %lld %lld %lld %lld %lld %lld %lld %lld\n",
          g_diag[0], g_diag[1], g_diag[2], g_diag[3], g_diag[4], g_diag[5], g_diag[6], g_diag[7]);
  fprintf(stderr, "@@P %lld %lld\n", AscendC::g_n_put, AscendC::g_put_db);
} } g_stageDump; }
'''

STAGE_LBL = {
    "#A-pre-CSR": "调用前其它臂", "#0-entry": "阶段0 入口", "#1-bbox": "阶段1 bbox",
    "#1b": "阶段1b 布局", "#2-hist": "阶段2 直方图", "#2b": "阶段3 归约",
    "#3-reduce": "阶段4 重排", "#4-reorder": "阶段5 按格", "#5-cells": "阶段6a 读cnt",
    "#6-out": "阶段6b out1", "#Z-exit": "阶段6c out0+尾",
}

STAGE_NAMES = ["#A-pre-CSR", "#0-entry", "#1-bbox", "#1b", "#2-hist", "#2b",
               "#3-reduce", "#4-reorder", "#5-cells", "#6-out"]

RE_S = re.compile(r"@@S (\d+) ((?:-?\d+ ){18}-?\d+)")
RE_L = re.compile(r"@@L (\d+) (\d+) (\d+)")
ANCHOR = re.compile(r"(?m)^(\s*)syncAll\(\);\s*(//\s*(#[0-9a-z]+).*)$")


def patch_shim():
    """GetValue/SetValue 加调用点行号；把 shim 自己的标量模拟（g_emul=1）分账；向量统计 lane、DMA 统计字节。"""
    s = rs.SHIMBASE
    old_decl = "static long long g_n_get = 0;"
    assert s.count(old_decl) == 1, "找不到 g_n_get 声明"
    s = s.replace(old_decl, old_decl +
                  " static long long g_line_get[40000] = {0}; static long long g_line_set[40000] = {0};"
                  " static long long g_emul = 0, g_emul_get = 0, g_emul_set = 0;"
                  " static long long g_lane = 0, g_db = 0;")
    old_g = "T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }"
    old_s = "void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }"
    assert s.count(old_g) == 1 and s.count(old_s) == 1, "GetValue/SetValue 签名变了"
    s = s.replace(old_g, "T GetValue(uint32_t i, int _ln = __builtin_LINE()) const "
                         "{ if (g_emul) { ++g_emul_get; } else { ++g_n_get; "
                         "g_line_get[_ln < 40000 ? _ln : 0]++; } return p[i]; }")
    s = s.replace(old_s, "void SetValue(uint32_t i, T v, int _ln = __builtin_LINE()) "
                         "{ if (g_emul) { ++g_emul_set; } else { ++g_n_set; "
                         "g_line_set[_ln < 40000 ? _ln : 0]++; } p[i] = v; }")
    # DMA 字节数
    old_dc = "g_n_dc += (long long)count - 1;"
    assert s.count(old_dc) == 1, "g_n_dc 计数点变了"
    s = s.replace(old_dc, old_dc + " g_db += (long long)count * (long long)sizeof(T);")
    # ★ UB→GM 的 DataCopyPad（shim L426）此前**一个计数器都不加** ⇒ out0/out1 的整片写回是隐形的
    old_gd = ("inline void DataCopyPad(LocalTensor<T> dst, const GlobalTensor<T> &src,\n"
              "                        DataCopyExtParams p, DataCopyPadExtParams<T> pp) {\n"
              "    (void)pp;\n"
              "    ++g_n_dc;")
    assert s.count(old_gd) == 1, "GM->UB DataCopyPad 变了"
    s = s.replace(old_gd,
                  "inline void DataCopyPad(LocalTensor<T> dst, const GlobalTensor<T> &src,\n"
                  "                        DataCopyExtParams p, DataCopyPadExtParams<T> pp,\n"
                  "                        int _ln = __builtin_LINE()) {\n"
                  "    (void)pp;\n"
                  "    ++g_n_dc; ++g_n_dcc;\n"
                  "    ++g_line_gd[_ln < 40000 ? _ln : 0];\n"
                  "    g_line_gdb[_ln < 40000 ? _ln : 0] += (long long)p.blockLen * (long long)p.blockCount;")

    old_up = ("inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n"
              "    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);")
    assert s.count(old_up) == 1, "UB->GM DataCopyPad 变了"
    s = s.replace(old_up,
                  "inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, "
                  "DataCopyExtParams p, int _ln = __builtin_LINE()) {\n"
                  "    ++g_n_put; g_put_db += (long long)p.blockLen;\n"
                  "    ++g_line_put[_ln < 40000 ? _ln : 0]; "
                  "g_line_pdb[_ln < 40000 ? _ln : 0] += (long long)p.blockLen;\n"
                  "    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);")
    s = s.replace("static long long g_put_db = 0;",
                  "static long long g_put_db = 0;"
                  " static long long g_line_put[40000] = {0};"
                  " static long long g_line_pdb[40000] = {0}; static long long g_line_gd[40000] = {0}; static long long g_line_gdb[40000] = {0};")
    s = s.replace("static long long g_lane = 0, g_db = 0;",
                  "static long long g_lane = 0, g_db = 0; static long long g_put_db = 0;"
                  " static long long g_put_n = 0;"
                  " static long long g_line_put[40000] = {0};"
                  " static long long g_line_pdb[40000] = {0}; static long long g_line_gd[40000] = {0}; static long long g_line_gdb[40000] = {0};")
    # 向量 lane 数（只统计带 uint32_t count 的算术族）
    s = s.replace("uint32_t count) { ++g_n_vec;",
                  "uint32_t count) { ++g_n_vec; g_lane += (long long)count;")
    return s


def build_exe():
    core = ab.SIM.extract_core(SRC)
    for old, new in rs.INJ:
        assert core.count(old) == 1, "INJ %s" % old[:50]
        core = core.replace(old, new)
    # shim 的标量模拟循环：打上 g_emul 标记，从内核真标量账里剔除
    _EM = [("for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }",
            "for (int32_t k = 0; k < count; ++k) { AscendC::g_emul = 1; dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); AscendC::g_emul = 0; }"),
           ("for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }",
            "for (int32_t k = 0; k < count; ++k) { AscendC::g_emul = 1; dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); AscendC::g_emul = 0; }")]
    _n_em = 0
    for old, new in _EM:
        if core.count(old) == 1:
            core = core.replace(old, new)
            _n_em += 1
    # 诊断：halo 分支的 5 个尺寸参数（每个核打印一行 @@D）—— 必须在 i0/j0 计算**之前**改 core
    _dg = "    if (useHalo) {\n        const uint32_t gpA = (uint32_t)((gp + 7) & ~7);"
    if core.count(_dg) == 1:
        core = core.replace(_dg,
            '    g_diag[0]=(long long)C; g_diag[1]=(long long)gy; '
            'g_diag[2]=(long long)gx; g_diag[3]=(long long)gp; '
            'g_diag[4]=(long long)gxa; g_diag[5]=(long long)useHalo; '
            'g_diag[6]=(long long)a.bid;\n' + _dg)

    # 诊断：cells 臂每核"几个格 / 每格几条查询 / 点池多大"
    if ALDIAG:
        _a1 = "LocalTensor<float> tB = u.tmp;\n                int32_t q = 0;"
        assert core.count(_a1) == 1, "aldiag anchor"
        core = core.replace(_a1,
            "LocalTensor<float> tB = u.tmp;\n"
            "                g_diag[4] += (long long)qn;"
            " if ((long long)al > g_diag[5]) { g_diag[5] = (long long)al; }"
            " g_diag[6] += 1;"
            " if ((long long)nsl > g_diag[7]) { g_diag[7] = (long long)nsl; }\n"
            "                int32_t q = 0;")

    _pre = "if (RadiusGlobalCSR<2, false>"
    global STAGE_NAMES
    if core.count(_pre) == 1:                        # 分派点在核心区内才插（可能被 extract_core 裁掉）
        core = core.replace(_pre, 'STAGE_SNAP(0, "#A-pre"); ' + _pre)
        STAGE_NAMES = ["#A-pre-CSR"] + STAGE_NAMES
        _BASE = 1
    else:
        _BASE = 0

    # 锚点：只在 RadiusGlobalCSR 体内插
    sig = "bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {"
    i0 = core.index(sig)
    j0 = core.index("\n#ifdef RADIUS_CPU_SHIM", i0)   # 函数体到显式实例化块为止
    body = core[i0:j0]
    _seq = [_BASE]          # 入口占 _BASE，锚点从 _BASE+1 开始（曾写 _BASE-1 ⇒ 与入口撞号）

    def _rep(m):
        _seq[0] += 1
        return (m.group(1) + "syncAll();   " + m.group(2) + "\n" + m.group(1) +
                'STAGE_SNAP(%d, "%s");' % (_seq[0], m.group(3)))

    n = len(ANCHOR.findall(body))
    body2 = ANCHOR.sub(_rep, body)
    # 入口快照
    k = body2.index("\n") + 1
    body2 = body2[:k] + '    STAGE_SNAP(%d, "#0-entry");\n' % _BASE + body2[k:]
    # 诊断：halo 分支的 5 个尺寸参数（每个核打印一行 @@D）
    _x = _seq[0] + 1
    jb = body2.rfind("\n    return true;")
    assert jb > 0, "找不到 return true"
    body2 = body2[:jb] + '\n    STAGE_SNAP(%d, "#Z-exit");' % _x + body2[jb:]
    STAGE_NAMES = STAGE_NAMES + ["#Z-exit"]
    core = core[:i0] + body2 + core[j0:]

    with io.open(ab.DRV, encoding="utf-8") as f:
        drv = "\n".join(l for l in f.read().split("\n") if "shim_fp16.h" not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, "DRVFIX %s" % old[:40]
        drv = drv.replace(old, new)

    parts = ["// autogen build/v2319_c6stage.py pkg=%s" % PKG,
             "#ifndef FPGATE_LAND", "#define FPGATE_LAND 8", "#endif",
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             "#define V2202_SHIM_INLINED 1", patch_shim(), rs.SHIMTXT,
             'using namespace AscendC;', "#define RADIUS_HAVE_VEC 1",
             STAGE_MACRO, core, LINE_DUMP, STAGE_DUMP,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, "_tu.cpp")
    exe = os.path.join(OUT, "_probe.exe")
    text = "\n".join(parts)
    with io.open(tu, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    # 核心起始行（1-based）→ 用于把 TU 行号映射回 core 行号
    core_off = text[:text.index(core)].count("\n") + 1
    p = subprocess.run([ab.GXX, "-O2", "-std=c++17", "-w", "-pthread", "-o", exe, tu],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or "") + (p.stderr or "")).split("\n") if "error:" in l]
        sys.stderr.write("\n".join(errs[:12]) + "\n")
        raise SystemExit("编译失败（见上）")
    print("包=%s  编译 OK  (锚点 %d + 入口 1 + 出口 1；shim 模拟环 %d 已分离)" % (PKG, n, _n_em))
    return exe, core_off, core


CASES = [
    ("c4_k64_n20480_m16384", 20480, 16384, 64, 0.126),
    ("c6_k17_n8192_m12288", 8192, 12288, 17, 0.126),
    ("c6_k17_n8192_m24576", 8192, 24576, 17, 0.126),
    ("c6_k31_n8192_m24576", 8192, 24576, 31, 0.126),
]


def main():
    exe, core_off, core = build_exe()
    core_lines = core.split("\n")
    agg_lines = {}       # tu_line -> [get, set]  跨用例累加
    agg_w = {}           # tu_line -> [写回次数, 字节]  跨用例累加
    agg_r = {}           # tu_line -> [读次数, 字节]  跨用例累加
    rows = []
    for name, n, m, k, r in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype="f32",
                          seed=(zlib.crc32(name.encode("utf-8")) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, "x_%s.txt" % name)
        raw, err = ab.run(exe, case, out, 40)
        ok = rs.cmp_gold(raw, case)[0] if raw is not None else None
        snaps = [(STAGE_NAMES[int(mm.group(1))] if int(mm.group(1)) < len(STAGE_NAMES)
                  else "#%s" % mm.group(1), [int(x) for x in mm.group(2).split()])
                 for mm in RE_S.finditer(err or "")]
        for mm in RE_L.finditer(err or ""):
            tl = int(mm.group(1))
            a = agg_lines.setdefault(tl, [0, 0])
            a[0] += int(mm.group(2))
            a[1] += int(mm.group(3))
        _dsig = set()
        _put = [0, 0]
        for mm in re.finditer(r"@@R (\d+) (\d+) (\d+)", err or ""):
            a = agg_r.setdefault(int(mm.group(1)), [0, 0])
            a[0] += int(mm.group(2)); a[1] += int(mm.group(3))
        for mm in re.finditer(r"@@W (\d+) (\d+) (\d+)", err or ""):
            _wl = int(mm.group(1))
            a = agg_w.setdefault(_wl, [0, 0])
            a[0] += int(mm.group(2)); a[1] += int(mm.group(3))
        for mm in re.finditer(r"@@D ((?:-?\d+ ){7}-?\d+)", err or ""):
            _dsig.add(tuple(int(x) for x in mm.group(1).split()))
        for mm in re.finditer(r"@@P (\d+) (\d+)", err or ""):
            _put[0] += int(mm.group(1)); _put[1] += int(mm.group(2))
        print("\n================ %s  (k=%d n=%d m=%d bn=40)  gold=%s  快照 %d 个"
              % (name, k, n, m, "OK" if ok else ("BAD" if ok is False else "?"), len(snaps)))
        if _dsig:
            _d = sorted(_dsig)[0]
            print("  [尺寸] C=%d gy=%d gx=%d gp=%d gxa=%d halo=%d （核 %d 个不同取值 = %d）"
                  % (_d[0], _d[1], _d[2], _d[3], _d[4], _d[5], _d[6], len(_dsig)))
            if ALDIAG:
                print("  [格账] 40 核合计: Σqn=%d  单格最大 al=%d  格×块 次数=%d  单格最大 nsl=%d"
                      % (_d[4], _d[5], _d[6], _d[7]))
                print("         ⇒ 每核 格×块=%.1f 次, 平均每格 %.1f 条查询"
                      % (_d[6] / 40.0, _d[4] / float(_d[6]) if _d[6] else 0.0))
        print("  [写回] UB→GM DataCopyPad 调用 %d 次、字节 %.1f KB  (每查询 %.1f B)"
              % (_put[0], _put[1] / 1024.0, _put[1] / float(m)))
        if len(snaps) < 2:
            print("  无阶段快照")
            continue
        print("  %-9s %8s %8s %8s %8s %9s %9s %7s %8s %6s %7s %11s %11s %7s" % (
            "阶段", "真get", "真set", "模拟g", "模拟s", "DC元素", "DC字节", "vec", "lane",
            "屏蔽", "bar", "模型价cyc", "折算cyc", "占%"))
        stage_mid = []
        tot = [0] * NC
        acc = {}
        for tag, d in snaps:            # 每核一个进程，各发一份 ⇒ 按序号跨进程求和
            a = acc.setdefault(tag, [0] * NC)
            for i in range(NC):
                a[i] += d[i]
                tot[i] += d[i]
        for tag in [x for x in STAGE_NAMES if x in acc]:
            d = acc[tag]
            px = sum(d[i] * PRICE[KEYS[i]] for i in range(NC))
            px2 = px + (d[14] + d[15]) * 0.036
            stage_mid.append((tag, d, px, px2))
        tpx2 = sum(x[3] for x in stage_mid)
        for tag, d, px, px2 in stage_mid:
            print("  %-9s %8d %8d %8d %8d %9d %9d %7d %8d %6d %7d %11.0f %11.0f %6.1f%%   "
                  "写回 %5d 次 %8.0f KB（均 %.0f B/次）" % (
                      tag, d[2], d[3], d[14], d[15], d[1], d[17], d[4], d[16], d[5], d[0],
                      px, px2, 100.0 * px2 / tpx2 if tpx2 else 0.0,
                      d[13], d[18] / 1024.0, (d[18] / float(d[13])) if d[13] else 0.0))
        _T = tot
        print("  %-9s %8d %8d %8d %8d %9d %9d %7d %8d %6d %7d %11.0f %11.0f" % (
            "合计", _T[2], _T[3], _T[14], _T[15], _T[1], _T[17], _T[4], _T[16], _T[5], _T[0],
            sum(_T[i] * PRICE[KEYS[i]] for i in range(NC)),
            sum(_T[i] * PRICE[KEYS[i]] for i in range(NC)) + (_T[14] + _T[15]) * 0.036))
        print("  每查询: 真get=%.2f 真set=%.2f 模拟g=%.2f 模拟s=%.2f DC元素=%.1f DC字节=%.0f B "
              "vec=%.2f lane=%.0f 屏蔽=%.2f bar=%.2f"
              % (_T[2] / m, _T[3] / m, _T[14] / m, _T[15] / m, _T[1] / m, _T[17] / m,
                 _T[4] / m, _T[16] / m, _T[5] / m, _T[0] / m))
        rows.append((name, m, _T, tpx2))

    # ---- 逐行归因
    if agg_lines:
        print("\n================ 逐行 GetValue / SetValue 归因（4 用例累计，映射回包内行号）")
        items = []
        for tl, (g, s) in agg_lines.items():
            cl = tl - core_off + 1
            src = core_lines[cl - 1].strip() if 1 <= cl <= len(core_lines) else "<shim/inner>"
            items.append((g * 7.4 + s * 7.4, cl, g, s, src))
        items.sort(reverse=True)
        tot_g = sum(i[2] for i in items)
        tot_s = sum(i[3] for i in items)
        print("  合计 Get=%d  Set=%d   涉及的源行数=%d" % (tot_g, tot_s, len(items)))
        print("  %5s %7s %7s %9s  %s" % ("行", "Get", "Set", "价cyc/4用例", "源码"))
        for px, cl, g, s, src in items[:TOP]:
            print("  %5d %7d %7d %9.0f  %s" % (cl, g, s, px, src[:110]))
    # ---- 读入逐行归因
    if agg_r:
        print("\n================ 读入（GM->UB DataCopyPad）逐行归因（4 用例累计）")
        ri = []
        for tl, (cn, by) in agg_r.items():
            cl = tl - core_off + 1
            src = core_lines[cl - 1].strip() if 1 <= cl <= len(core_lines) else "<shim/inner>"
            ri.append((by, cl, cn, by, src))
        ri.sort(reverse=True)
        print("  %5s %8s %11s %10s  %s" % ("行", "次数", "字节KB", "均B/次", "源码"))
        for pb, cl, cn, by, src in ri[:14]:
            print("  %5d %8d %11.0f %10.0f  %s"
                  % (cl, cn, by / 1024.0, (by / float(cn)) if cn else 0.0, src[:104]))
        print("  读入合计 %d 次 / %.1f MB"
              % (sum(x[2] for x in ri), sum(x[1] for x in ri) / 1048576.0))
    # ---- 写回逐行归因
    if agg_w:
        print("\n================ 写回（UB→GM DataCopyPad）逐行归因（4 用例累计）")
        wi = []
        for tl, (c, b) in agg_w.items():
            cl = tl - core_off + 1
            src = core_lines[cl - 1].strip() if 1 <= cl <= len(core_lines) else "<shim/inner>"
            wi.append((b, cl, c, b, src))
        wi.sort(reverse=True)
        print("  %5s %8s %11s %10s  %s" % ("行", "次数", "字节KB", "均B/次", "源码"))
        for pb, cl, c, b, src in wi[:14]:
            print("  %5d %8d %11.0f %10.0f  %s"
                  % (cl, c, b / 1024.0, (b / float(c)) if c else 0.0, src[:104]))
        print("  写回合计 %d 次 / %.1f MB"
              % (sum(x[2] for x in wi), sum(x[1] for x in wi) / 1048576.0))

    return 0


if __name__ == "__main__":
    sys.exit(main())
