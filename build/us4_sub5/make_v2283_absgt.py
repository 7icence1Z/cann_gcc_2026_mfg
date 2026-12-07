# -*- coding: utf-8 -*-
"""[v2283-c5-absgt] v2282 的**备胎**：把 `CompareScalar(CMPMODE::NE)` 换成
`Abs` + `CompareScalar(CMPMODE::GT, 0.5f)`，其余逐字节不动。

触发条件（lead 一句话即可开跑）：平台报 `CMPMODE::NE` 不支持 / `CompareScalar` 第 4 参非法。
若平台报的是 `And` 一族错误 —— 本备胎**不适用**（`And` 是整条机制的地基，没有替代品）。

语义：`t = ppj - qi` 是整数（|t| ≤ 65536 ⇒ fp32 精确）⇒ `|t| ∈ {0} ∪ [1, ...]`
⇒ `|t| > 0.5 ⟺ t != 0 ⟺ ppj != qi`，与 NE 版逐位等价。
代价：多 1 条全宽 op（`Abs`, w lane）+ 1 道屏障 ⇒ 掩码域 1.13w lane（NE 版 1.06w），
仍比旧 5-op 链（5w）省 77%。
"""
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2282-c5-andmask')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2283-c5-absgt')

if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)
    print('copied -> v2283-c5-absgt')

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(p, encoding='utf-8', newline='').read()

OLD = """                        if (DD == 3) {
                            CompareScalar(u.msk2, tB, 0.0f, CMPMODE::NE, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            neMsk = true;
                        } else {"""
NEW = """                        if (DD == 3) {
                            // [v2283 · 唯一变量] `CMPMODE::NE` 的备胎：`|t| > 0.5 ⟺ t != 0`（t 是整数）。
                            //   只用 `Abs`（官方数学 API，`count` 语义与 `Muls` 同）与 `CMPMODE::GT`
                            //   （包内已有 `LE` 的真机先例，GT/LE 是同一组比较谓词的镜像）。
                            Abs(tB, tB, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            CompareScalar(u.msk2, tB, 0.5f, CMPMODE::GT, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            neMsk = true;
                        } else {"""
assert t.count(OLD) == 1, ('anchor', t.count(OLD))
t = t.replace(OLD, NEW)

# `Abs` 在真机上是 `Abs(dst, src, calCount)`；本地桩由 build/us4_sub5/suite_and.py 注入
assert '\r\n' not in t, 'CRLF leaked'
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
n = len(t.encode('utf-8'))
print('patched v2283: %d B  crlf=%d' % (n, io.open(p, 'rb').read().count(b'\r\n')))
