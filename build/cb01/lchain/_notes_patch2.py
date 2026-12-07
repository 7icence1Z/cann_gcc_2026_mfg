import io
p = r'D:\cann_gcc_2026_mfg\ops\radius\v1440-lchain\NOTES.md'
t = io.open(p, encoding='utf-8').read()

a = """   （`rowOK` 60 / 查询点 X 165 / 未归属 154 不动）。**反证**："""
b = """   （`rowOK` 60 / 查询点 X 165 / 未归属 154 不动）。两端各算一次分：c1 `42.4 → 48.1`、c7 `42.3 → 47.9`
   ⇒ 均分 **+1.4**（8 格等权，用 2026-11-23 那套 `tbest`）。**反证**："""
assert t.count(a) == 1
t = t.replace(a, b)

c = """3. 逐查询屏障是否必要："""
d = """3. **预登记第 4 条（c1/c7 不得比父包慢 > 2%）本机给不出数**（无 NPU）⇒ 只能等判题读数。若判题 c1/c7 慢于父包
   2% 以上，本包**回滚**，不许用「别处赚回来」辩解。
4. 逐查询屏障是否必要："""
assert t.count(c) == 1
t = t.replace(c, d)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok', len(t))
