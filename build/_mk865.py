# -*- coding: utf-8 -*-
"""v865-qg128 = v848 的 cells 臂组大小 512 -> 128（每条查询被迫扫的候选数 ∝ 组大小）。"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v848-clamp-gridpair")
DST = pathlib.Path("ops/radius/v865-qg128")
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")

OLD = """            for (int first=0; first<size; first+=512) {
                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);"""
assert t.count(OLD) == 1, t.count(OLD)
NEW = """            // [v865 · 本包唯一变量] cells 臂的**组大小** 512 -> 128。
            //   组内候选集 = 组里所有查询「球外包盒」的**并集**；盒体积 ∝ 组大小，
            //   而每条查询都要把整个并集扫一遍 ⇒ **每条查询被迫扫的候选数 ∝ 组大小**。
            //   实测反推（v848，F≈1968 cycle/查询）：滤波 n*0.94/nq ≈ 38，配对项 1930/0.94 ≈ 2050 个候选
            //   —— 与「满宽 2048 lane」逐项吻合；而每条查询真正需要的只有 64/命中率 ≈ 400 个。
            //   缩组 ⇒ 候选 ÷4，代价是滤波次数 ×4（38→152 cycle）⇒ 预估 F≈634 ⇒ c4 约 205 µs。
            //   语义安全：小组的并集盒子仍完整包住组内每条查询的 [p-r,p+r] 盒 ⇒ 不漏候选；
            //   候选按全局下标升序压实 ⇒ 每条查询的 first-K 截断点逐项不变。
            for (int first=0; first<size; first+=128) {
                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<128 ? size-first : 128);"""
t = t.replace(OLD, NEW)
p.write_text(t, encoding="utf-8", newline="\n")
b = p.read_bytes()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
print("first+=128:", b"first+=128" in b, "| 512 left:", t.count("512"))
