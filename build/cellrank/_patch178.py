import io
p = r"ops\radius\v178-closedattrl\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8").read()
orig = s

# 1) signature: add jself
old_sig = """__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,"""
new_sig = """__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t jself,"""
assert s.count(old_sig) == 1
s = s.replace(old_sig, new_sig)

# 2) five exclusion sites: i -> jself
for n in (0, 1, 2, 3):
    o = "if (!(ignSame && (j + %d) == i)) {" % n
    nn = "if (!(ignSame && (j + %d) == jself)) {" % n
    assert s.count(o) == 1, (n, s.count(o))
    s = s.replace(o, nn)
o = "if (!(ignSame && (j) == i)) {"
nn = "if (!(ignSame && (j) == jself)) {"
assert s.count(o) == 1
s = s.replace(o, nn)

# 3) window block: add jself computation with unconditioned yb
old_win = """        int64_t xb = 0;
        int64_t xe = 0;
        if (b < a.bx) {
            xb = a.px[b];
            xe = a.px[b + 1];
        }"""
new_win = """        int64_t xb = 0;
        int64_t xe = 0;
        int64_t jself = i;
        if (b < a.bx) {
            xb = a.px[b];
            xe = a.px[b + 1];
            // [v178] 本查询"自己那个点"在 x 里的全局号：jself = px[b] + (i - py[b])
            //   = i + px[b] - py[b]。剔除条件恢复成**批内号**相等 (j - px[b]) == (i - py[b])，
            //   等价于 j == jself。
            //   ⚠️ 陷阱：v115 写的是 `const int64_t yb = a.seg ? a.py[b] : 0;` —— yb 被 seg 门控，
            //   seg == 0 时会退化成全局号 j == i。本包必须让 yb **无条件**取 py[b]，
            //   否则 bx > 1 而 by == 1 的合成用例测不出来（b 恒为 0，px[0]=py[0]=0），
            //   真机上一遇到 px[b] != py[b] 的批必然错。
            const int64_t yb = (b < a.by) ? a.py[b] : 0;
            jself = i + xb - yb;
        }"""
assert s.count(old_win) == 1
s = s.replace(old_win, new_win)

# 4) call site
old_call = "RadiusScanQuery<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
new_call = "RadiusScanQuery<DD, FP16>(i, xb, xe, jself, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
assert s.count(old_call) == 1
s = s.replace(old_call, new_call)

# 5) doc comment above the scan function
s = s.replace(
  "// [v173] 剔除条件改成**全局号相等** j == i（题面 L254 逐字），不再是批内号 (j-xb)==(i-yb)。",
  "// [v178] 剔除条件**回退成批内号**相等：j == jself，jself = i + px[b] - py[b]\n"
  "//   （= px[b] + (i - py[b])）。窗口仍是 v173 的闭合批窗 [px[b], px[b+1])。")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched OK, lines:", s.count("\n") + 1)
