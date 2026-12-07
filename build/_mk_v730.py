# -*- coding: utf-8 -*-
"""建 v730-qcells-chunk512 = v728（64 格）之上把查询块大小 128 → 512。

机制（读 L2191-2197 得到的硬事实，不是模型）：
    for cell:  size = RadiusCellRows(该格的查询下标)          ← 每格一次
               for (first=0; first<size; first+=128)
                   RadiusCellGroup(first, min(128,size-first))  ← **每次都把全量 n 点重扫一遍**
⇒ 点重扫遍数 = Σ_cells ceil(每格查询数 / 128)，与 m、格分布都无关。
   c4（m≈22000、64 格 ⇒ 每格 ~344 条）: ceil(344/128)=3 ⇒ 64×3 = **192 遍**（v728 的实测点）
   c5（m≈5100、64 格 ⇒ 每格 ~80 条）  : ceil(80/128)=1  ⇒ 64×1 =  **64 遍**（已经是 1 块，本包不动它）
把块抬到 512 ⇒ c4 每格 1 块 ⇒ **64 遍（−67%）**；c5 不变。

为什么加大块**不会**放大候选集（关键，否则本包会自伤）：
    格内查询是**原始顺序**、没做空间排序 ⇒ 任意 128 条子集的包围盒**已经几乎等于整格的包围盒**
    （`RadiusCellGroup` 用查询包围盒 lo/hi 做盒筛，L2065-2074）⇒ 精确阶段工作量 `m·n/nc` **与块大小无关**。
⇒ 本包只吃「点重扫遍数」这一项，c4 的线性项约减半。

唯一变量：块大小 128 → 512（`ys` 的步长、`counts` 容量、chunk 循环、`RadiusCellExact` 的 `d*128`）。
UB：`ys` 1.5 KB→6 KB、`counts` 0.5 KB→2 KB ⇒ 170 KB → 178 KB（上限 188 KB，static_assert 同步改）。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v728-qcells-nc64"
DST = r"ops\radius\v730-qcells-chunk512"
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

edits = [
    # 1) ys / counts 扩容 + static_assert
    ("    LocalTensor<float> ys{TPosition::VECCALC, 170*1024, 3*128};\n"
     "    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+1536, 128};\n",
     "    // [v730] 查询块 128 → 512：块越大，点重扫遍数越少（见包内 NOTES 的遍数表）。\n"
     "    LocalTensor<float> ys{TPosition::VECCALC, 170*1024, 3*512};\n"
     "    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n"),
    ('static_assert(170*1024+1536+128*4 <= 192512, "query-cell UB end");',
     'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");'),
    # 2) RadiusCellExact 里的查询步长
    ("            Adds(v, u.packed(d), -u.ys.GetValue(d*128+q), al);",
     "            Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);"),
    # 3) RadiusCellGroup 装载查询坐标的步长
    ("            u.ys.SetValue(d*128+q,p[d]);",
     "            u.ys.SetValue(d*512+q,p[d]);"),
    # 4) 主循环的块大小
    ("            for (int first=0; first<size; first+=128) {\n"
     "                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<128 ? size-first : 128);\n"
     "            }",
     "            for (int first=0; first<size; first+=512) {\n"
     "                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);\n"
     "            }"),
]
for old, new in edits:
    assert txt.count(old) == 1, "锚点命中 %d 次：%r" % (txt.count(old), old[:60])
    txt = txt.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v728 = 159801, Δ=%+d)" % (len(raw) - 159801))
for tok in ["3*512}", "170*1024+6144, 512}", "d*512+q", "first+=512", "size-first<512"]:
    assert tok in txt, tok
assert "3*128}" not in txt and "d*128+q" not in txt
print("5 处锚点全部自检 OK")
print("UB 末端 =", 170*1024+6144+512*4, "B（上限 192512）")
