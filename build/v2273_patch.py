# -*- coding: utf-8 -*-
"""v2273-c6-diro1：从 v2272（= v2265 + ①）复制并落地两处改动。

改动 1（主）：`kW` 的 32 B 判据 `(k & 7) != 0` → `(k & 3) != 0`。
  依据：`o1` 是 int64 ⇒ 行字节 `k*8`、起始 `qi*k*8`，32 B 对齐 ⇔ `qi*k*8 % 32 == 0` ⇔ `qi*k % 4 == 0`；
  `k % 4 == 0` 时对**任意 qi** 成立 ⇒ 不需要 gST 中转。
  且 `rst = kW ? ceil8(k) : k`（L4226）⇒ 一旦 `kW=false` 自动 `rst == kk8 == kk`，
  `!kW` 的整条路径（`Cast` count、`DataCopyPad` 长度 `kk8*8 == kk*8`、槽跨步 `tq*kk8`）**全部自然正确**，
  UB 源基址 `tq*k*8` 也是 32 B 倍数 ⇒ 无需改任何长度。
改动 2：c6 档（`DD==2 && !FP16 && k<64 && !ignSame`）把 `postS` 的 `qn<=8` 放宽到 `qn<=32`。
"""
import io, os, shutil

SRC = r'ops\radius\v2272-csr-prefix-c6'
DST = r'ops\radius\v2273-c6-diro1'

if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)
    print('copied ->', DST)
else:
    print('dst exists, reuse')

P = os.path.join(DST, r'op_kernel\radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in s, 'CRLF 污染'

# ---- 改动 1：kW 判据 ----
A1 = '    const bool kW = ((a.k & 7) != 0);'
B1 = (
'    //   ===== [v2273 · DIRO1] `o1` 行 32 B 对齐的**充要**判据 = `k % 4 == 0`，不是 `k % 8 == 0` =====\n'
'    //   `o1` 元素是 int64（8 B）⇒ 行字节 `k*8`、行首偏移 `qi*k*8`；32 B 落盘要求\n'
'    //     `qi*k*8 % 32 == 0  ⇔  qi*k % 4 == 0`。\n'
'    //   `k % 4 == 0` 时对**任意 qi** 恒成立（qi 奇偶无关）⇒ 无需 gST 中转，可直写 `gO1`。\n'
'    //   `k % 4 != 0`（k=15/17/…）时 `qi` 乱序**无法**分组对齐 ⇒ 保留 gST（+ `qa=8` 只在\n'
'    //   `RadiusUbDirect` 那种"本核自持连续 qi 区间"的臂里成立，CSR 的 qi 是格内重排后的乱序）。\n'
'    //   关键自洽：`rst = kW ? ceil8(k) : k`（下方 L4226）⇒ `!kW` 自动 `rst == kk8 == kk`，\n'
'    //   `Cast` 计数 / `DataCopyPad` 长度 `kk8*8 == k*8` / 槽跨步 `tq*kk8` / UB 源基址 `tq*k*8`\n'
'    //   **全部保持原样正确**（`k%4==0 ⇒ k*8` 是 32 B 倍数）⇒ 本包不需要改任何长度。\n'
'    const bool kW = ((a.k & 3) != 0);')
assert s.count(A1) == 1, 'kW 锚点'
s = s.replace(A1, B1)

# ---- 改动 2：postS6 ----
A2 = '        const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));'
B2 = (
'        //   ===== [v2273 · C+1] c6 档单独放宽 postS 门 `qn<=8 → qn<=32` =====\n'
'        //   `postS` = 跳过整池 `RadiusSortPoolG`，改在压实后按查询做标量插入/希尔排序\n'
'        //   （L5239-5263，`u.dd` 内原地排 `nh` 个 j，恢复 j 升序 ⇒ first-K 契约不变）。\n'
'        //   ⚠️ 代数结论（本包同时写进 NOTES）：per-query 付 `O(nh log nh)` 标量，\n'
'        //   省下的是 `整池排序/nq`；**`nq` 越大越不划算**。judge c6 每核 `nq≈512` ⇒ 本门\n'
'        //   对 c6 是**死门**（`qn>32`），落地它只为零风险对齐设计；**不许**再把 32 往上抬。\n'
'        const bool postS6 = (DD == 2) && (!FP16) && (a.k < 64) && (!a.ignSame);\n'
'        const bool postS = spOK && (!useHalo)\n'
'                           && (postS6 ? (qn <= 32) : (((DD) == 3) ? (qn <= 16) : (qn <= 8)));')
assert s.count(A2) == 1, 'postS 锚点'
s = s.replace(A2, B2)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('PATCH OK bytes=%d lines=%d' % (len(s.encode('utf-8')), s.count('\n')))
