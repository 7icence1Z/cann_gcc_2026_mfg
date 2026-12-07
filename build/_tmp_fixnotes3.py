import io

p = 'ops/radius/v2145-c5-break/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()

anchor = '## 10. 未做 / 不许假设'
add = '''### 9.1 门禁口径的两个坑（都踩过）

- **`build/_suite_vec.py` 对本包无校验力**：它的 CPU stub 里没有 `Sort32 / MrgSort / MrgSortSrcList`
  ⇒ CSR 臂编译不过（`'MrgSort' was not declared in this scope`）。本包的正门禁是 `build/v2145_verify.py`
  （自带 `ch.SORT_STUB` 的向量驱动），不要拿 29 用例说"没跑门禁"。
- **`ok=0/40` 不等于本包错**：`c5-lowm / c5-m2048 / c5-dense-r2` 三例是**预登记**的"臂未进"（§6），
  它们仍要满足 `B == P` 逐字节相同（已满足）。变异体只在**进臂的 6 例**上被要求见火。

'''
t = t.replace(anchor, add + anchor, 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok bytes', len(t.encode('utf-8')))
