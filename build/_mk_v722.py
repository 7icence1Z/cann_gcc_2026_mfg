# -*- coding: utf-8 -*-
"""建 v722-qcells-arm = v648 原文 + Codex 的查询格新臂（唯一变量）。

v721 的问题：它把 v648 的 `RadiusScanQuery`（多批/标量路径 128 行）整段重写了，c2 因此 WA
（判题机在 c2 之后直接跳过 c3–c8，ms 三格一个读数都没拿到）。
本包只做一件事：把新臂（`RadiusCellUB` + 4 个 RadiusCell* + `RadiusQueryCells`）与它的**一行调用**
插进 v648 原文，其余**逐字节不动** ⇒ c1/c2/c7/c8 与纪录同源同行为。
"""
import io, os, shutil, hashlib, re

SRC = r"ops\radius\v648-finegate"
DONOR = r"ops\radius\v721-qcells\op_kernel\radius.cpp"
DST = r"ops\radius\v722-qcells-arm"

FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
         "op_host/radius.cpp"]

donor = io.open(DONOR, encoding="utf-8", newline="").read().split("\n")

# ---- 1) 从 donor 里精确切出新臂：`struct RadiusCellUB {` 起，到 `RadiusQueryCells` 的收尾 `}` ----
start = None
for i, l in enumerate(donor):
    if l.startswith("struct RadiusCellUB {"):
        start = i
        break
assert start is not None, "donor 里找不到 struct RadiusCellUB"
qstart = None
for i in range(start, len(donor)):
    if l is not None and donor[i].startswith("__aicore__ inline bool RadiusQueryCells("):
        qstart = i
        break
assert qstart is not None, "donor 里找不到 RadiusQueryCells"
end = None
depth = 0
opened = False
for i in range(qstart, len(donor)):
    depth += donor[i].count("{") - donor[i].count("}")
    if "{" in donor[i]:
        opened = True
    if opened and depth == 0:
        end = i           # 含收尾 `}` 这一行
        break
assert end is not None and end > qstart, "RadiusQueryCells 收尾括号没找到"
block = donor[start:end + 1]
while block and block[-1].strip() == "":
    block.pop()
print("新臂切片：donor L%d..L%d（%d 行），首行=%r，末行=%r" % (
    start + 1, end + 1, len(block), block[0][:40], block[-1][:40]))

# ---- 2) 复制 v648 整包 ----
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in FILES:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

# ---- 3) 插入新臂（放在 RadiusRunRange 之前，与 donor 里的相对位置一致）----
ANCHOR = "template <int DD, bool FP16>\n__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,"
assert txt.count(ANCHOR) == 1
WRAP = ["#ifdef RADIUS_HAVE_VEC",
        "// ===== [v722 · 本包唯一新增] Codex 的查询侧空间分组臂（原样搬入，未改一个字符）=====",
        "//   设计见 ops/radius/v722-qcells-arm/NOTES.md 与 2_roxy/overnight_1124_querycells/MODEL.md；",
        "//   审计见 2_roxy/overnight_1124_querycells/AUDIT_spatialc6.md。",
        ""] + block + ["", "#endif  // RADIUS_HAVE_VEC（v722 新臂）"]
txt = txt.replace(ANCHOR, "\n".join(WRAP) + "\n\n" + ANCHOR)

# ---- 4) 插入唯一一行调用：v648 的向量区入口 ----
CALL_ANCHOR = "#ifdef RADIUS_HAVE_VEC\n    // [v368 · 第 158 炮]"
assert txt.count(CALL_ANCHOR) == 1, "调用锚点命中 %d 次" % txt.count(CALL_ANCHOR)
CALL = ("#ifdef RADIUS_HAVE_VEC\n"
        "    // [v722 · 本包唯一新增] 查询侧空间分组：128 个空间格 × 全量点重扫（`128*n`，与 m 无关）\n"
        "    //   只在**严格单批**（bx==1 ∧ by==1）时试；内部还有 m>=512 / n>=1024 / k%8==0 的 fail-closed 闸\n"
        "    //   ⇒ c1/c7(m=75)、c2/c8(多批) 一律不进，与 v648 逐字节同路。\n"
        "    if (a.bx == 1 && a.by == 1 &&\n"
        "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"
        "    // [v368 · 第 158 炮]")
txt = txt.replace(CALL_ANCHOR, CALL)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw

# ---- 5) 静态自检：新臂引用的 a.* 字段与助手函数在 v648 里都必须存在 ----
body = "\n".join(block)
fields = sorted(set(re.findall(r"\ba\.([A-Za-z_]\w*)", body)))
head = txt.split("template <int DD, bool FP16>\n__aicore__ inline bool RadiusQueryCells")[0]
struct_m = re.search(r"struct RadiusCoreArgs \{(.*?)\n\};", txt, re.S)
assert struct_m, "找不到 RadiusCoreArgs"
struct_txt = struct_m.group(1)
missing = [f for f in fields if not re.search(r"\b%s\b" % f, struct_txt)]
print("新臂引用字段:", ", ".join(fields))
print("RadiusCoreArgs 缺失字段:", missing if missing else "无")
helpers = sorted(set(re.findall(r"\b(Radius[A-Za-z_]\w*)", body)))
TYPES = {"RadiusCoreArgs", "RadiusCellUB"}          # 类型名，不是函数
undef = [h for h in helpers if h not in TYPES and not re.search(r"\b%s\s*\(" % h, txt)]
print("新臂调用助手:", ", ".join(helpers))
print("v648 中未定义:", undef if undef else "无")
assert not missing and not undef

print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v648 = 145732, Δ=%+d)" % (len(raw) - 145732))
