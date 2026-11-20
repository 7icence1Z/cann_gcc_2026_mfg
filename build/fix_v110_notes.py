import io
from pathlib import Path
p = Path("ops/radius/v110-vec/NOTES.md")
t = io.open(p, encoding="utf-8").read()

old = """1. **必须用 `Gather` 取列**：x 是 `[N,3]` 连续，点的三个分量间隔 12 B，而搬运算子最小粒度 32 B
   \u21d2 `DataCopy` / `DataCopyPad` 都取不出列（`docs/research/vector_api.md` \u00a72.8）\u3002"""
new = """1. **必须用 `Gather` 取列**：x 是 `[N,3]` 连续，点的三个分量间隔 12 B，而搬运算子最小粒度 32 B
   \u21d2 `DataCopy` / `DataCopyPad` 都取不出列（`docs/research/vector_api.md` \u00a72.8)\u3002
   **\u26a0\ufe0f Gather 的 `srcOffset` \u4e0e `srcBaseAddr` \u90fd\u662f\u5b57\u8282\u57df\uff0c\u4e0d\u662f\u5143\u7d20\u57df\uff01**
   \u4f9d\u636e\uff1a`refs/others/code/op_kernel/linalg_pinv.cpp:63` \u5199 `indices.SetValue(i, i * pitch * sizeof(float))`\u3001
   `:67` \u5199 `Gather(norms, matrix, indices, column * sizeof(float), n)` \u2014\u2014 \u4e24\u5904\u90fd\u663e\u5f0f\u4e58 4\u3002
   \u6240\u4ee5\u7d22\u5f15\u8868\u5b58 `e * DD * 4`\uff083 \u7ef4 \u21d2 12 \u5b57\u8282\u6b65\u957f\uff09\uff0c\u53e6\u4e24\u5217\u9760 `srcBaseAddr = 4 / 8` \u53d6\uff0c\u4e09\u5217\u5171\u7528\u4e00\u4efd\u7d22\u5f15\u8868\u3002"""
assert t.count(old) == 1
t = t.replace(old, new, 1)

old = """6. \u89c4\u7ea6\u7528 `ReduceMax(dst, src, sharedTmpBuffer, mask, repeatTime, srcRepStride, calIndex)`
   \u2014\u2014 9.0.0 **\u6ca1\u6709** `ReduceMode` \u5f62\u53c2\uff08\u6587\u6863 \u00a72.5\uff09\u3002"""
new = """6. \u89c4\u7ea6\u7528 **`WholeReduceMax(dst, src, mask, repeatTimes, dstRepStride, srcBlkStride, srcRepStride)`**\uff0c
   `mask` \u662f `uint64_t[2]` \u8f66\u9053\u4f4d\u63a9\u7801\uff08\u5168 1 = fp32 \u4e00\u4e2a repeat \u7684 64 \u4e2a\u5143\u7d20\u5168\u9009\uff09\u3001
   `srcRepStride = 8`\uff0832 B \u5757\uff09\u3001`dstRepStride = 1` \u21d2 \u7ed3\u679c\u843d\u5728 `gg[r*8]`\u3002
   \u4f9d\u636e\uff1a`linalg_pinv.cpp:70` `WholeReduceMax(red, prod, mask, 1, 1, 1, 8)` \u4e0e `:69` \u7684
   `uint64_t mask[2] = {available, 0}`\u3002\uff08\u539f\u5b9a\u7684 7 \u53c2 `ReduceMax(\u2026, mask, repeat, srcRepStride, calIndex)`
   \u53ea\u6709\u6587\u6863\u4f9d\u636e\u3001\u65e0\u4ed3\u5185\u5b9e\u8bc1\uff0c\u5df2\u653e\u5f03\u3002\uff09"""
assert t.count(old) == 1
t = t.replace(old, new, 1)

old = """- `tools/radius_hostsim_vec.py`\uff08\u5e26 AscendC \u5411\u91cf\u6869\u7684\u5bf9\u7167\u53f0\uff09645 \u7528\u4f8b **0 \u5904\u4e0d\u4e00\u81f4**"""
new = """- `tools/radius_hostsim_vec.py`\uff08\u5e26 AscendC \u5411\u91cf\u6869\u7684\u5bf9\u7167\u53f0\uff0c\u6869\u91cc Gather \u6309\u5b57\u8282\u57df\u5b9e\u73b0\uff09645 \u7528\u4f8b **0 \u5904\u4e0d\u4e00\u81f4**"""
assert t.count(old) == 1
t = t.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("NOTES updated")
