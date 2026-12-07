# -*- coding: utf-8 -*-
"""[v2100 · csr-s3] 网格粗化 + 两级直方图归约：46 用例 40 线程真同步门禁。

本包唯一变量（`op_kernel/radius.cpp` 的 `RadiusGlobalCSR` 内）：

  * TOP-1 **网格粗化 + 运行时直方图宽度 `Cp`**
      `DD==2 && m/40 < 64` ⇒ `Gs=16, Cp=256`（256 格上限）；
      `DD==2 && m/40 >= 64` ⇒ `Gs=32, Cp=1024`（= 血统包，逐字节不变）；
      `DD==3` ⇒ `Gs=10, Cp=1000`（= 血统包）。
      `Cp` 必须在阶段 1 之前定下来，因为 `histB/oTot` 决定 `gPH/gQH/gST` 的 GM 偏移。
  * TOP-2 **阶段 3 两级归约**（40 行 → 8 个 5 核块部分和 → 每核 13 行）：
      `gPH/gQH` 由 40 行扩到 **48 行**；组首核（`bid%5==0`）先折出 8 个部分和（`syncAll(); // #2b`），
      然后每核 1 笔连续 DMA 读 8 行部分和（`tot` + 组前缀）＋ 1 笔读本组前 `loc` 行（行前缀）。
      语义：`tot == Σ_{r<40} row[r]`、`hrow == Σ_{r<bid} row[r]` ⇒ 与「40 行全读」**逐位等价**。

patch 链与 v2097 门禁同源（`build/v2071_gate/gate_v2071_csr.py` 的
`CASE_PATCHES/ASSERT_PATCHES/T9_HALO_PATCHES` + `build/v2072_gate/gate_v2072_csr.py` 的
`HOT_PATCH/EXTRA_CASES/AFTER_PATCH`），本文件追加：

  * 探针 8 -> 21 槽（新占 15~20）：
      id 15/16/17 = 40 核里 `Gs==16 / 32 / 10` 的核数（每次真进 CSR 的 run 恰好 40 落一档）；
      id 18 = 阶段 3 首核相（8 个 `bid%5==0` 的核各 1 次）⇒ 每 run 8；
      id 19 = 第 2 级归约真执行（点/查询各 40 核）⇒ 每 run 80；
      id 20 = 组内前缀行 DMA（`loc>0` 的 32 核 × 2 个直方图）⇒ 每 run 64。
  * 断言：真进 CSR 的用例，`Gs` 档位必须与 `(DD, m)` 推出的档**完全**一致，
    `(首核相, 二级归约, 组内行) == (8, 80, 64)`；fail-closed 用例必须 `首核相 == 归约 == 0`。
  * 静态审计：唯一变量只落在 `RadiusGlobalCSR`；其余 4 文件与血统包逐字节相同；LF-only；
    `< 399360 B`；所有 `DataCopyPad` 字节长度 32 B 对齐；禁构造物扫描。

用法：
  python -X utf8 -B build/v2100_gate/gate_v2100_s3.py                 # 46 例全跑
  python -X utf8 -B build/v2100_gate/gate_v2100_s3.py v2100-c3        # 调试单跑（断言会报不全）
"""
import difflib
import hashlib
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2100_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2100-csr-s3"
PARENT = "v2098-us4-break6"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
KER_PARENT = ROOT / "ops" / "radius" / PARENT / "op_kernel" / "radius.cpp"


def _load(rel, name):
    spec = importlib.util.spec_from_file_location(name, str(ROOT / rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load_v2072():
    return _load("build/v2072_gate/gate_v2072_csr.py", "g2072")


def load_v2071():
    m = _load("build/v2071_gate/gate_v2071_csr.py", "g2071")
    m.OUT = OUT
    m.PKG = PKG
    m.KER = KER
    m.OUTD = "os.path.join(ROOT, 'build', 'v2100_gate', '_out')"
    return m


# ---------------------------------------------------------------- probes 8 -> 21
PROBE21 = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 21, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 21; ++i) { pbv[t * 21 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[21] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    # 11 = 每核 qn 总和（驱动取 max）；13 = 每线程 nb 上界（驱动取 max）；其余累加
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 21; ++i) {\n"
     "                if (i == 11 || i == 13) { if (pbv[t * 21 + i] > pb[i]) { pb[i] = pbv[t * 21 + i]; } }\n"
     "                else { pb[i] += pbv[t * 21 + i]; }\n"
     "            }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' cache=%lld fon=%lld pfx=%lld part=%lld g16=%lld g32=%lld g10=%lld'
     ' lwr=%lld red=%lld lx=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10],'
     ' pb[11], pb[15], pb[16], pb[17], pb[18], pb[19], pb[20]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[21] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }\n    ++g_pb[id];",
     "    if (id < 0 || id >= 21) { return; }\n"
     "    if (id == 11) { g_pb[11] += v; return; }   // [v2072] 本核 Stage-5 实处理查询数（驱动取 max）\n"
     "    if (id == 13) { if (v > g_pb[13]) { g_pb[13] = v; } return; }   // [v2091] 本线程 nb 上界\n"
     "    ++g_pb[id];"),
]

# ---------------------------------------------------------------- 新增用例
#   (name, n, m, d, k, r, f16, ign, same, hot, hit)
S3_CASES = [
    ("    ('qbimodal-d2',         20480,  8192,  2, 64,  0.126, 0,  0,  0,  4, 1),  # 双簇查询",
     "    ('qbimodal-d2',         20480,  8192,  2, 64,  0.126, 0,  0,  0,  4, 1),  # 双簇查询\n"
     "    # ---- [v2100 · TOP-1/TOP-2] 网格粗化阈值 + 两级归约：判题形状与边界 ----\n"
     "    ('v2100-c3-f16-n4k',     4096,  1500,  2, 64,  0.126, 1,  0,  0,  0, 1),"
     "  # c3：m/40=37 ⇒ Gs=16 Cp=256，16²=256 格整满\n"
     "    ('v2100-c3-dense',       4096,  1500,  2, 64,  0.250, 1,  0,  0,  0, 1),"
     "  # 同档 8²=64 格，候选池更密\n"
     "    ('v2100-c3-sat',         4096,  1500,  2, 64,  0.450, 1,  0,  0,  0, 1),"
     "  # 池近饱和（al64≈1476，仍 < pcap 4096 ⇒ 走 !spOK 批路）\n"
     "    ('v2100-c3-same-ign',    4096,  1500,  2, 64,  0.126, 1,  1,  1,  0, 1),"
     "  # 同点集 + 剔除 j==i\n"
     "    ('v2100-c3-m1024',       4096,  1024,  2, 64,  0.126, 1,  0,  0,  0, 1),"
     "  # m 下界，每核 26 条查询\n"
     "    ('v2100-gs16-m2559',     4096,  2559,  2, 64,  0.126, 0,  0,  0,  0, 1),"
     "  # 2559/40=63 ⇒ Gs=16（阈值下侧）\n"
     "    ('v2100-gs32-m2560',     4096,  2560,  2, 64,  0.126, 0,  0,  0,  0, 1),"
     "  # 2560/40=64 ⇒ Gs=32（阈值上侧）\n"
     "    ('v2100-c4-f32-n4k',     4096,  3200,  2, 64,  0.126, 0,  0,  0,  0, 1),"
     "  # c4 形状：Gs=32 Cp=1024\n"
     "    ('v2100-c4-same-ign',    4096,  3200,  2, 64,  0.126, 0,  1,  1,  0, 1),"
     "  # 同点集 + 剔除 j==i（Gs=32 档）\n"
     "    ('v2100-c5-f16-d3',      4096,  3200,  3, 64,  0.200, 1,  0,  0,  0, 1),"
     "  # c5 形状：DD=3 ⇒ Gs=10 Cp=1000，10³=1000 格整满\n"
     "    ('v2100-c5-dense-d3',    4096,  3200,  3, 64,  0.350, 1,  0,  0,  0, 1),"
     "  # 6³=216 格 + 每查询命中量够 k\n"
     "    ('v2100-grid-degen',     4096,  1500,  2, 64,  2.000, 1,  0,  0,  0, 0),"
     "  # r 撑满跨度 ⇒ gg<=2 ⇒ 40 核一致退标量"),
]

# ---------------------------------------------------------------- 断言（依赖 AFTER_PATCH 之后的文本）
S3_ASSERTS = [
    ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}; PART = {}",
     "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}; PART = {}"
     "; G16 = {}; G32 = {}; G10 = {}; LWR = {}; RED = {}; LX = {}"),
    ("        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)', note[1])",
     "        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)"
     " g16=(\\d+) g32=(\\d+) g10=(\\d+) lwr=(\\d+) red=(\\d+) lx=(\\d+)', note[1])"),
    ("            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))\n"
     "            PART[name] = int(mhl.group(5))",
     "            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))\n"
     "            PART[name] = int(mhl.group(5))\n"
     "            G16[name] = int(mhl.group(6)); G32[name] = int(mhl.group(7))\n"
     "            G10[name] = int(mhl.group(8))\n"
     "            LWR[name] = int(mhl.group(9)); RED[name] = int(mhl.group(10))\n"
     "            LX[name] = int(mhl.group(11))"),
    ("        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'",
     "        # ---- [v2100] TOP-1 档位 + TOP-2 两级归约的**真实执行证据** ----\n"
     "        #   15/16/17 = 40 核里 Gs==16/32/10 的核数（每 run 恰好 40 落一档）；\n"
     "        #   18 = 首核相（8 个 bid%5==0 的核各 1 次）⇒ 8；19 = 第 2 级归约（点/查询各 40）⇒ 80；\n"
     "        #   20 = 组内前缀行 DMA（loc>0 的 32 核 × 2 个直方图）⇒ 64。\n"
     "        _v2_bad = 0\n"
     "        _v2_on = []\n"
     "        for _mc in CASES:\n"
     "            if not _mc[10]:\n"
     "                continue\n"
     "            _mm = int(_mc[2]); _dd = int(_mc[3])\n"
     "            _gs = 10 if _dd == 3 else (16 if ((_mm // 40) < 64) else 32)\n"
     "            _exp = {16: (40, 0, 0), 32: (0, 40, 0), 10: (0, 0, 40)}[_gs]\n"
     "            _got = (G16.get(_mc[0], -1), G32.get(_mc[0], -1), G10.get(_mc[0], -1))\n"
     "            _tri = (LWR.get(_mc[0], -1), RED.get(_mc[0], -1), LX.get(_mc[0], -1))\n"
     "            if _got != _exp or _tri != (8, 80, 64):\n"
     "                _v2_bad += 1\n"
     "                print('  FAIL：[v2100] %s（m=%d d=%d ⇒ m/40=%d ⇒ Gs=%d）'\n"
     "                      '(g16,g32,g10)=%r（应 %r），(首核相,二级归约,组内行)=%r（应 (8, 80, 64)）'\n"
     "                      % (_mc[0], _mm, _dd, _mm // 40, _gs, _got, _exp, _tri))\n"
     "            else:\n"
     "                _v2_on.append(_mc[0])\n"
     "        for _mc in CASES:\n"
     "            if _mc[10]:\n"
     "                continue\n"
     "            if LWR.get(_mc[0], -1) != 0 or RED.get(_mc[0], -1) != 0:\n"
     "                _v2_bad += 1\n"
     "                print('  FAIL：[v2100] fail-closed 用例 %s 走到了阶段 3（首核相=%r 归约=%r）'\n"
     "                      % (_mc[0], LWR.get(_mc[0], -1), RED.get(_mc[0], -1)))\n"
     "        if _v2_bad:\n"
     "            bad += _v2_bad\n"
     "        else:\n"
     "            print('  [v2100] 执行证据：%d 个真进 CSR 的用例档位全中；逐例 (Gs,首核相,归约,组内行) = %s'\n"
     "                  % (len(_v2_on),\n"
     "                     ' '.join('%s=(%d,%d,%d,%d)'\n"
     "                              % (_c[0],\n"
     "                                 10 if int(_c[3]) == 3 else"
     " (16 if ((int(_c[2]) // 40) < 64) else 32),\n"
     "                                 LWR.get(_c[0], -1), RED.get(_c[0], -1), LX.get(_c[0], -1))\n"
     "                              for _c in CASES if _c[10])))\n"
     "        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'"),
]


# ---------------------------------------------------------------- [0/4] 单元测试
def step_unit():
    print("================ [0/4] RadiusCsrPrefixVec 单元测试（含 Cp=256） ================", flush=True)
    g = load_v2071()
    # [v2100] 追加宽度 256（TOP-1 的 c3 档）：`Cp` 是运行时宽度，前缀和必须对任意 8 的倍数成立
    old_cs = "const int cs[] = {1024, 1000, 996, 13, 8, 7, 1};"
    new_cs = "const int cs[] = {1024, 1000, 256, 996, 13, 8, 7, 1};"
    old_ci = "for (int ci = 0; ci < 7; ++ci) {"
    new_ci = "for (int ci = 0; ci < 8; ++ci) {"
    assert old_cs in g._MAIN and old_ci in g._MAIN, "v2071 _MAIN 的 cs[] 锚点变了"
    g._MAIN = g._MAIN.replace(old_cs, new_cs, 1).replace(old_ci, new_ci, 1)
    return g.step_unit()


# ---------------------------------------------------------------- [1/4] 静态审计
_DP_EXPR = {
    "Cp * 4u": lambda cp: cp * 4,
    "5u * Cp * 4u": lambda cp: 5 * cp * 4,
    "8u * Cp * 4u": lambda cp: 8 * cp * 4,
    "loc * (int32_t)Cp * 4u": lambda cp: None,      # 变量长度：由 `Cp % 8 == 0` 传递保证
}

def step_src_audit():
    print("================ [1/4] 静态审计（血统/唯一变量/对齐/规模） ================", flush=True)
    bad = 0
    child = ROOT / "ops" / "radius" / PKG
    parent = ROOT / "ops" / "radius" / PARENT
    # (a) 除 `op_kernel/radius.cpp` 外的 3 个上传文件必须与血统包逐字节相同（唯一变量只许落在内核）
    for rel in ("op_host/radius.cpp", "op_kernel/radius_tiling.h",
                "op_kernel/tiling_key_radius.h"):
        if (parent / rel).read_bytes() != (child / rel).read_bytes():
            bad += 1
            print("  FAIL：%s 与血统包 %s 不同（唯一变量只许落在 op_kernel/radius.cpp）"
                  % (rel, PARENT))
    # `NOTES.md` 必须是本包自己写的（不许原样拷贝血统包），且 sid 写「未发」
    nm = child / "NOTES.md"
    if not nm.is_file():
        bad += 1
        print("  FAIL：缺 NOTES.md")
    else:
        ntxt = nm.read_bytes().decode("utf-8")
        if ntxt == (parent / "NOTES.md").read_bytes().decode("utf-8"):
            bad += 1
            print("  FAIL：NOTES.md 与血统包逐字节相同（等于没写）")
        if "未发" not in ntxt:
            bad += 1
            print("  FAIL：NOTES.md 必须写 sid「未发」（不许借别包的 sid）")
        print("  NOTES.md：%d B  md5=%s  含「未发」= %s"
              % (len(ntxt.encode("utf-8")),
                 hashlib.md5(nm.read_bytes()).hexdigest()[:16], "未发" in ntxt))
    raw = KER.read_bytes()
    txt = raw.decode("utf-8")
    ncrlf = raw.count(b"\r\n")
    print("  op_kernel/radius.cpp：%d B  md5=%s  CRLF=%d" % (len(raw), hashlib.md5(raw).hexdigest(), ncrlf))
    if ncrlf != 0:
        bad += 1
        print("  FAIL：CRLF %d 处（A6 会整包拦下）" % ncrlf)
    if len(raw) >= 399360:
        bad += 1
        print("  FAIL：体积 %d B >= 399360 B（平台 404 KB 编译超时）" % len(raw))
    # (b) 全部差异行必须落在 RadiusGlobalCSR 内部
    ptxt = KER_PARENT.read_bytes().decode("utf-8")
    cl = txt.split("\n")
    pl = ptxt.split("\n")
    i0 = next(i for i, l in enumerate(cl) if "inline bool RadiusGlobalCSR" in l)
    i1 = next(i for i in range(i0 + 1, len(cl)) if cl[i].startswith("template <"))
    changed = []
    sm = difflib.SequenceMatcher(None, pl, cl, autojunk=False)
    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == "equal":
            continue
        for b in range(b0, b1):
            changed.append(b)
        print("  %-7s 血统 L%d..L%d (%d) -> 本包 L%d..L%d (%d)"
              % (tag, a0 + 1, a1, a1 - a0, b0 + 1, b1, b1 - b0))
    out = [b for b in changed if not (i0 <= b < i1)]
    if out:
        bad += 1
        print("  FAIL：%d 行改动落在 RadiusGlobalCSR(L%d..L%d) 之外：%s"
              % (len(out), i0 + 1, i1, [(b + 1) for b in out[:8]]))
    else:
        print("  唯一变量：%d 行改动全部落在 RadiusGlobalCSR (L%d..L%d) 内 ✓"
              % (len(changed), i0 + 1, i1))
    # (c) 禁构造物 + 无 unsigned<->浮点强转
    forb = ("(float)(", "Muls<", "CAST_FLOOR", "Select(", "Duplicate<int64_t>",
            "PRINTF", "getenv")
    hit = 0
    for b in changed:
        for p in forb:
            if p in cl[b]:
                hit += 1
                print("  FAIL：L%d 出现禁用构造 %r：%s" % (b + 1, p, cl[b].strip()[:100]))
    if hit:
        bad += hit
    else:
        print("  禁构造物扫描：%d 条改动行 0 命中 ✓" % len(changed))
    # (d) 所有 DataCopyPad 字节长度必须 32 B 对齐（三种 Cp 全查）
    import re
    exprs = set()
    for b in changed:
        # 只认 `{1u, <长度>, 0u, 0u, 0u}` 形态（DataCopyPad 的 DataCopyExtParams）
        for m in re.finditer(r"\{(.{0,90}?),\s*0u\s*,\s*0u\s*,\s*0u\s*\}", cl[b]):
            e = m.group(1).strip()
            if e.startswith("1u,"):
                e = e[3:].strip()
            if e.startswith("(uint32_t)"):
                e = e[len("(uint32_t)"):].strip()
            if e.startswith("(") and e.endswith(")"):
                e = e[1:-1].strip()          # 只剥一层外层括号（内层 `(int32_t)` 保留）
            exprs.add(e)
    bad_al = 0
    for e in sorted(exprs):
        if e not in _DP_EXPR:
            bad_al += 1
            print("  FAIL：DataCopyPad 长度表达式 %r 不在白名单里（无法核 32 B 对齐）" % e)
            continue
        vals = [(cp, _DP_EXPR[e](cp)) for cp in (256, 1000, 1024)]
        ns = ["%d=%s" % (cp, "%-6s" % v if v is not None else "变量")
              for cp, v in vals]
        for cp, v in vals:
            if v is not None and v % 32 != 0:
                bad_al += 1
                print("  FAIL：长度 %r 在 Cp=%d 时 = %d B，不是 32 的倍数" % (e, cp, v))
        print("  长度 %-22s ⇒ %s" % (e, '  '.join(ns)))
    if bad_al:
        bad += bad_al
    else:
        print("  对齐判据：%d 个长度表达式 × 3 种 Cp 全部 32 B 对齐 ✓" % len(exprs))
    # (e) TOP-1/TOP-2 的关键常量确实在位
    for need in ("constexpr int32_t C = (DD == 2) ? 1024 : 1000;",
                 "const int32_t Gs = (DD == 3) ? 10 : (((m / 40) < 64) ? 16 : 32);",
                 "const uint32_t Cp = (uint32_t)((DD == 3) ? 1000 : ((Gs == 16) ? 256 : 1024));",
                 "const uint64_t histB = 48ull * (uint64_t)Cp * 4ull;",
                 "if (gg > Gs) { gg = Gs; }",
                 "syncAll();                                   // #2b（40 核无条件到达）"):
        if need not in txt:
            bad += 1
            print("  FAIL：缺少关键行 %r" % need)
    # (f) 预算投影（只打印，不判；运行时由 `oTot + 32 > m*kk*8` 兜底）
    for nm, m, dd, k, cp in (("c3", 1500, 2, 64, 256), ("c4", 3200, 2, 64, 1024),
                             ("c5", 3200, 3, 64, 1000)):
        histB = 48 * cp * 4
        pStep = (4 * 4096 + 31) & ~31
        npool = 3 if dd == 2 else 4
        nqA = 4
        oTot = 40 * 8 * 4 + 2 * histB + nqA * ((4 * m + 31) & ~31) + npool * pStep
        lim = m * k * 8
        flag = "OK" if oTot + 32 <= lim else "OVER"
        print("  预算 %s：histB=%d  2*histB=%d  oTot≈%d  上限 m*kk*8=%d  %s"
              % (nm, histB, 2 * histB, oTot, lim, flag))
        if oTot + 32 > lim:
            bad += 1
            print("  FAIL：%s 的 GM 直方图放不进 o0" % nm)
    if bad == 0:
        print("  静态审计：PASS ✓")
    return bad


# ---------------------------------------------------------------- [2/4] prefire
def step_prefire():
    print("================ [2/4] prefire check（%s，无 --parent：全新包口径） ================" % PKG,
          flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                        "ops/radius/%s" % PKG], cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("prefire check FAILED (rc=%d)" % r.returncode)
    return 0


# ---------------------------------------------------------------- [3/4] 46 例矩阵
def run_case_matrix():
    g = load_v2071()
    m2072 = load_v2072()
    text = g.SRC.read_text(encoding="utf-8")
    patches = ([("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % PKG),
                ("OUTD = os.path.join(HERE, '_out')", "OUTD = %s" % g.OUTD),
                # [v2100] 血统包 v2098 的 `RadiusSmallDirect` 用了 `HardEvent::MTE2_S`；
                #   `shim2dt.h` 没这个枚举（`shim2098.h` = 逐字 + 只补 3 个枚举成员，见 v2098 门禁注释）
                ("spec.loader.exec_module(ab)",
                 "spec.loader.exec_module(ab)\n"
                 "ab.SHIM = os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h')")]
               + PROBE21 + g.CASE_PATCHES + g.ASSERT_PATCHES + g.T9_HALO_PATCHES
               + m2072.HOT_PATCH + m2072.EXTRA_CASES + m2072.AFTER_PATCH
               + S3_CASES + S3_ASSERTS)
    for old, new in patches:
        assert old in text, "anchor missing: %r" % (old[:120],)
        text = text.replace(old, new, 1)
    dst = OUT / "_run_matrix.py"
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("\n================ [3/4] 46-case 40-thread A/B matrix（%s）================" % PKG,
          flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)] + sys.argv[1:],
                       cwd=str(ROOT))
    return r.returncode


def main():
    a = step_unit()
    if a != 0:
        print("\nGATE FAILED on %s（前缀和单元测试）" % PKG, flush=True)
        return a
    b = step_src_audit()
    if b != 0:
        print("\nGATE FAILED on %s（静态审计）" % PKG, flush=True)
        return 1
    step_prefire()
    rc = run_case_matrix()
    if rc != 0:
        print("\nGATE FAILED on %s (rc=%d)" % (PKG, rc), flush=True)
        return rc
    print("\nGATE PASSED ON %s!" % PKG, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
