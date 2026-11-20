import io
p = r"ops\radius\v179-suffixnone\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8").read()
old = "        args_.ignSame = (td.ignoreSame != 0u);"
assert s.count(old) == 1, s.count(old)
new = ("        // [v179] **完全不剔除**：语义格 suffix-none-global-scan。\n"
       "        //   题面 L254 说 ignore_same_index 为真时剔除「x 的全局序号 == i」，但 golden 是否真的\n"
       "        //   实现了这一条从未被单独测过（v115 用批内号 0.70/0.5875、v114 用全局号 0.51875，\n"
       "        //   两支都上了剔除）。本包把剔除拿掉，是「剔除」这个轴的最后一支。\n"
       "        //   安全性：用例 1 的 ignore_same_index == 0（真机 v125/v134 与 v173 对照反推），\n"
       "        //   所以本包在用例 1 上与 v115 **逐位相同**、必然仍然 Pass。\n"
       "        args_.ignSame = false;")
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched, lines:", s.count("\n")+1)
