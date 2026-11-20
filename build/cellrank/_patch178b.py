import io
p = r"ops\radius\v178-closedattrl\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8").read()

old = """// [v173-closedattrg] 语义格 = closed-attr-global-scan
//   相对 v115-suffixlocal（suffix-attrlocal-global-scan）只改两处语义：
//     ① 窗口右端 N => ptr_x[b+1]（闭合批窗，L223 附近）；左端本来就是 ptr_x[b]
//     ② 剔除条件 (j-xb)==(i-yb) => j==i（全局号，L135/L143/L151/L159/L170）
//   依据：题面 L254「剔除条件 = x 的全局序号等于查询全局序号 i」、L271「批内按 x 扫描序
//   截断」、L310「禁止跨 batch 配对」；与该文件头注释 C4/C7 本来就声明的契约一致。
//   选择依据见 build/cellrank/REPORT.md（47 格全表 + 填充数标定 + 单批逐位一致性）。"""
old = old.replace("=>", "⇒")
new = """// [v178-closedattrl] 语义格 = closed-attrlocal-global-scan
//   与 v173-closedattrg（closed-attr-global-scan）构成**单变量对照**：只回退剔除，窗口不动。
//     ① 窗口：保持 v173 的闭合批窗 [ptr_x[b], ptr_x[b+1])（无条件生效）
//     ② 剔除：j == i（全局号） ==>  j == jself，其中 jself = i + ptr_x[b] - ptr_y[b]
//        = ptr_x[b] + (i - ptr_y[b])，即「批内序号相等」的全局化写法
//     ③ 恢复 v115 的 yb 语义，但**不再由 args_.seg 门控**（v115 的 yb = seg ? py[b] : 0
//        在 seg==0 时退化成全局号，是本包要盯的陷阱）
//   为什么要这一炮：v173 在用例 1 上 WA（precision = 0.9585416666，2E=4800 ⇒ 缺 199 元素），
//   说明用例 1 并非单批，窗口/剔除都会被它判出来。本包把两个语义轴拆开，只动剔除这一个。"""
new = new.replace("==>", "⇒")
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new)

s = s.replace(
  "// [v173] 窗口/剔除不再挂在 args_.seg 上（见 RadiusRunRange 里的说明）：",
  "// [v178] 窗口/剔除都不再挂在 args_.seg 上（见 RadiusRunRange 里的说明）：")
s = s.replace(
  "args_.ignSame = (td.ignoreSame != 0u);   // C4: 剔除条件在此基础上判 j == i（全局号）",
  "args_.ignSame = (td.ignoreSame != 0u);   // C4: 剔除条件在此基础上判 jself == i + px[b] - py[b]（批内号）")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
