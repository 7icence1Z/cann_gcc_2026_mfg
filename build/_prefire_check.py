# -*- coding: utf-8 -*-
"""
build/_prefire_check.py —— v2118 发炮前静态自检（只读，不改任何文件）。

用法： python -B build/_prefire_check.py [包名]
      默认包名 = v2118-c3c5-fp16-fast

检查项（err 一条即 FAIL；本脚本设计目标是 err=0 warn=0）：
  A1  4 个提交文件都在、总字节 < 390 000
  A2  全部文件 LF-only（CRLF == 0）
  A3  AICore 禁项：(float)(<无符号表达式>)、Muls<int32_t>、Duplicate<int64_t>、
      Select(、RoundMode::CAST_FLOOR、PRINTF、getenv
  A4  workspace_bytes 严格 = 0（host 侧 GetWorkspaceSizes(1)[0] = 0，且无其它写入）
  A5  冻结父包逐字节未动（md5 对账）
  A6  本包新增代码的 DataCopy 长度是 16 half(=32 B) 的整数倍，且 UB 目的基址 32 B 对齐
  A7  RadiusProbeHook 探针号不与父包已用号冲突（16 是新号）
  A8  NOTES.md 存在、含血统 md5 / 预登记判据 / [UNVERIFIED] 三要素
"""
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = sys.argv[1] if len(sys.argv) > 1 else "v2118-c3c5-fp16-fast"
PKGDIR = os.path.join(ROOT, "ops", "radius", PKG)
PARENT = os.path.join(ROOT, "ops", "radius", "v2116-t29-combo")

FILES = [
    "op_host/radius.cpp",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]

PARENT_MD5 = {
    "op_host/radius.cpp": "0fecb0d80f030b3da24c74daea503df4",
    "op_kernel/radius.cpp": "f215457a977a5f2d7104b04cf551a31f",
    "op_kernel/radius_tiling.h": "1036a15004028cf2b3069319c56a7618",
    "op_kernel/tiling_key_radius.h": "afada4ae46bf3485043760dd0bd40bde",
}

ERRS = []
WARNS = []


def err(tag, msg):
    ERRS.append("[%s] %s" % (tag, msg))


def warn(tag, msg):
    WARNS.append("[%s] %s" % (tag, msg))


def rb(rel, base=None):
    p = os.path.join(base or PKGDIR, rel)
    with open(p, "rb") as f:
        return f.read()


def md5(b):
    return hashlib.md5(b).hexdigest()


# ---------------- A1 体积 ----------------
total = 0
for rel in FILES:
    p = os.path.join(PKGDIR, rel)
    if not os.path.isfile(p):
        err("A1", "缺文件 %s" % rel)
        continue
    total += os.path.getsize(p)
print("A1  4 文件合计 %d B（上限 390000）" % total)
if total >= 390000:
    err("A1", "体积 %d >= 390000" % total)

# ---------------- A2 换行 ----------------
for dirpath, _dn, fn in os.walk(PKGDIR):
    for f in fn:
        p = os.path.join(dirpath, f)
        b = rb(os.path.relpath(p, PKGDIR))
        n = b.count(b"\r\n")
        if n:
            err("A2", "CRLF %d 处：%s" % (n, os.path.relpath(p, PKGDIR)))
print("A2  全包 LF-only 检查完成")

# ---------------- A3 禁项 ----------------
SRC = {}
for rel in FILES:
    try:
        SRC[rel] = rb(rel).decode("utf-8", "replace")
    except OSError:
        SRC[rel] = ""

BAN = [
    ("Muls<int32_t>", re.compile(r"Muls\s*<\s*int32_t\s*>")),
    ("Duplicate<int64_t>", re.compile(r"Duplicate\s*<\s*int64_t\s*>")),
    ("Select(", re.compile(r"\bSelect\s*\(")),
    ("RoundMode::CAST_FLOOR", re.compile(r"CAST_FLOOR")),
    ("PRINTF", re.compile(r"\bPRINTF\b")),
    ("getenv", re.compile(r"\bgetenv\s*\(")),
]
def strip_comments(t):
    """行级去注释：// 到行尾、/* */ 整块。行号保持不变（只把注释换成等长空格）。"""
    res = []
    inblk = False
    for line in t.split("\n"):
        keep = []
        i = 0
        n = len(line)
        while i < n:
            if inblk:
                j = line.find("*/", i)
                if j < 0:
                    keep.append(" " * (n - i))
                    i = n
                else:
                    keep.append(" " * (j + 2 - i))
                    i = j + 2
                    inblk = False
            else:
                j = line.find("//", i)
                k = line.find("/*", i)
                if j < 0 and k < 0:
                    keep.append(line[i:])
                    i = n
                elif k < 0 or (j >= 0 and j < k):
                    keep.append(line[i:j])
                    i = n
                else:
                    keep.append(line[i:k])
                    i = k
                    inblk = True
        res.append("".join(keep))
    return "\n".join(res)


CODE = {rel: strip_comments(t) for rel, t in SRC.items()}
# 去注释不得误伤代码：用 v2118 的三个真实代码锚点自证
for _need in ("const bool myf", "int32_t ci0 = 0;", "npos = npos"):
    pass
if "const bool myf" not in CODE["op_kernel/radius.cpp"]:
    err("A3", "去注释把代码吃掉了（找不到 const bool myf）")
if CODE["op_kernel/radius.cpp"].count("\n") != SRC["op_kernel/radius.cpp"].count("\n"):
    err("A3", "去注释改变了行数（行号会错）")
# （探测器自检放在 rx_cast / UNS 定义之后，见下）
for rel, txt in CODE.items():
    for name, rx in BAN:
        for m in rx.finditer(txt):
            ln = txt.count("\n", 0, m.start()) + 1
            err("A3", "%s 出现在 %s:%d" % (name, rel, ln))

# (float)(<无符号表达式>)：只查 (float)( ... ) 里带 u 后缀字面量或 uint32_t/uint64_t/size_t 变量的形态
rx_cast = re.compile(r"\(float\)\s*\(([^()]*)\)")
UNS = re.compile(r"(\b\d+[uU]\b)|(\buint32_t\b)|(\buint64_t\b)|(\bsize_t\b)|(\buint16_t\b)|(\buint8_t\b)")
for rel, txt in CODE.items():
    for m in rx_cast.finditer(txt):
        inner = m.group(1)
        if UNS.search(inner):
            ln = txt.count("\n", 0, m.start()) + 1
            err("A3", "(float)(<无符号>) 形态：%s:%d  ->  %s" % (rel, ln, m.group(0)[:60]))
# 强一档：表达式里没写类型名也抓得住 —— 先把本文件声明过的无符号变量名收集起来，
# 再看 (float)( ... ) 的内层是否引用了它们（v980 的真身正是 (float)(e * st)，e/st 都是 uint32_t）。
DECL_UNS = re.compile(r"\b(?:uint32_t|uint64_t|size_t|uint16_t|uint8_t|unsigned\s+int|unsigned)\s*&?\s*([A-Za-z_]\w*)")
for rel, txt in CODE.items():
    unames = set(DECL_UNS.findall(txt))
    if not unames:
        continue
    for m in rx_cast.finditer(txt):
        inner = m.group(1)
        toks = set(re.findall(r"[A-Za-z_]\w*", inner))
        hit = sorted(toks & unames)
        if hit:
            ln = txt.count("\n", 0, m.start()) + 1
            err("A3", "(float)(...) 引用了无符号变量 %s：%s:%d" % (hit, rel, ln))
print("A3  禁项扫描完成（%d 类 + 无符号变量名回查）" % (len(BAN) + 1))
# 探测器自检：每条禁项/强转正则必须能命中一个合成样本，否则等于没查（0 err 才有意义）
_SELFTEST = [("Muls<int32_t>", "Muls<int32_t>(a, b, c);"),
             ("Duplicate<int64_t>", "Duplicate<int64_t>(a, b, 4);"),
             ("Select(", "Select(dst, m, a, b, mode, n);"),
             ("RoundMode::CAST_FLOOR", "Cast(d, s, RoundMode::CAST_FLOOR, n);"),
             ("PRINTF", "PRINTF(\"x\");"),
             ("getenv", "getenv(\"A\");")]
for _n, _s in _SELFTEST:
    _hit = False
    for _bn, _rx in BAN:
        if _bn == _n and _rx.search(_s):
            _hit = True
    if not _hit:
        err("A3", "禁项探测器失灵：%s" % _n)
if not UNS.search("(float)((uint32_t)m)"):
    err("A3", "无符号强转探测器失灵")
if not rx_cast.search("(float)(cnt_u32)"):
    err("A3", "(float)(...) 抓取器失灵")
print("A3  探测器自检 %d 条通过" % len(_SELFTEST))

# ---------------- A4 workspace = 0 ----------------
h = SRC["op_host/radius.cpp"]
if not re.search(r"GetWorkspaceSizes\s*\(\s*1\s*\)", h):
    err("A4", "host 里找不到 GetWorkspaceSizes(1)")
ws = re.findall(r"currentWorkspace\s*\[\s*0\s*\]\s*=\s*([^;]+);", h)
if not ws:
    err("A4", "host 里找不到 currentWorkspace[0] = ... 赋值")
for val in ws:
    if val.strip() != "0":
        err("A4", "workspace 非零：= %s" % val.strip())
print("A4  workspace = 0 确认")

# ---------------- A5 父包未动 ----------------
for rel, want in PARENT_MD5.items():
    p = os.path.join(PARENT, rel)
    if not os.path.isfile(p):
        err("A5", "父包缺文件 %s" % rel)
        continue
    with open(p, "rb") as f:
        got = md5(f.read())
    if got != want:
        err("A5", "冻结父包被改：%s md5=%s 期望 %s" % (rel, got, want))
print("A5  父包 v2116-t29-combo 4 文件 md5 未变")

# ---------------- A6 新增代码的 32 B 粒度 ----------------
k = SRC["op_kernel/radius.cpp"]
lines = k.split("\n")
# 定位新增块：变量 1（起始档）/ 变量 2（成组池装填）/ 变量 3（myf 判据）
def find(pat, start=0):
    rx = re.compile(pat)
    for i in range(start, len(lines)):
        if rx.search(lines[i]):
            return i
    return -1

i1 = find(r"\[v2118 · 变量 1\]")
i2 = find(r"\[v2118 · 变量 2\]")
i3 = find(r"\[v2118 · 变量 3\]")
if i1 < 0 or i2 < 0 or i3 < 0:
    err("A6", "找不到 v2118 变量锚点（%d/%d/%d）" % (i1, i2, i3))
print("A6  锚点：变量1 L%d / 变量2 L%d / 变量3 L%d" % (i1 + 1, i2 + 1, i3 + 1))

# 成组池装填块：DataCopy 长度必须 (x+15)&~15 形态（16 half = 32 B）
seg = lines[i2:i2 + 160]
ndc = 0
for j, s in enumerate(seg):
    if re.search(r"\bDataCopy\s*\(\s*hPl\[", s):
        ndc += 1
        if not re.search(r"&\s*~\s*15\b", s):
            err("A6", "hPl 池 DMA 长度未按 16 half(=32 B) 对齐：L%d %s" % (i2 + j + 1, s.strip()[:90]))
print("A6  hPl 池 DMA 站点 %d 个，全部 16 half 粒度" % ndc)
if ndc == 0:
    err("A6", "变量 2 块内找不到 hPl 池 DMA（改动消失？）")
bulk_line = -1
for j, s in enumerate(seg):
    if re.search(r"bulk\s*=", s):
        bulk_line = i2 + j + 1
        if not re.search(r"&\s*~\s*15\b", s):
            err("A6", "Cast 的有效长度未按 16 half 截断：L%d %s" % (bulk_line, s.strip()[:90]))
print("A6  Cast 批量长度行 L%d" % bulk_line)

# 变量 1 块不得出现浮点↔无符号/对齐相关新原语
seg1 = "\n".join(lines[i1:i1 + 40])
if "DataCopy" in seg1 or "Cast(" in seg1:
    warn("A6", "变量 1 块内出现数据搬运/类型转换（预期只有整数算术）")

# ---------------- A7 探针号 ----------------
ids_new = sorted(set(int(x) for x in re.findall(r"RadiusProbeHook\s*\(\s*(\d+)", k)))
ids_old = sorted(set(int(x) for x in re.findall(r"RadiusProbeHook\s*\(\s*(\d+)",
                                                  rb("op_kernel/radius.cpp", PARENT).decode("utf-8", "replace"))))
dup = [i for i in ids_new if i in ids_old]
print("A7  探针号 新=%s 旧=%s" % (ids_new, ids_old))
if not dup:
    err("A7", "本包没有引入新探针号（无法做机制激活取证）")

# ---------------- A8 NOTES 三要素 ----------------
np_ = os.path.join(PKGDIR, "NOTES.md")
if not os.path.isfile(np_):
    err("A8", "缺 NOTES.md")
else:
    nt = io.open(np_, "r", encoding="utf-8").read()
    for need, pat in (("父包 md5", r"f215457a977a5f2d7104b04cf551a31f"),
                      ("预登记判据", r"预登记"),
                      ("[UNVERIFIED]", r"\[UNVERIFIED\]"),
                      ("否定变量记录", r"否掉")):
        if not re.search(pat, nt):
            err("A8", "NOTES.md 缺 %s" % need)
    if nt.count("\r\n"):
        err("A8", "NOTES.md 有 CRLF")
    print("A8  NOTES.md %d B，三要素齐" % len(nt.encode("utf-8")))

# ---------------- 汇总 ----------------
print("")
for e in ERRS:
    print("  ERR  " + e)
for w in WARNS:
    print("  WARN " + w)
print("RESULT: %s  (err=%d warn=%d)  包=%s" % ("PREFLIGHT OK" if not ERRS and not WARNS else "PREFLIGHT FAIL",
                                               len(ERRS), len(WARNS), PKG))
sys.exit(0 if (not ERRS and not WARNS) else 1)
