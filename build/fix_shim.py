import io
from pathlib import Path
# 1) 桩：补 PIPE_ALL 与单参 SetGlobalBuffer
p = Path("build/vec_shim.h")
t = io.open(p, encoding="utf-8").read()
t = t.replace("constexpr int32_t PIPE_V = 0;",
              "constexpr int32_t PIPE_V = 0;\nconstexpr int32_t PIPE_ALL = 1;\nconstexpr int32_t PIPE_S = 2;", 1)
t = t.replace("    void SetGlobalBuffer(T *ptr, uint32_t) { p = ptr; }",
              "    void SetGlobalBuffer(T *ptr) { p = ptr; }\n    void SetGlobalBuffer(T *ptr, uint32_t) { p = ptr; }", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("shim patched")
# 2) 反证脚本：锚点换成新内核里的 Mins 行
b = Path("build/mk_v110_broken.py")
tb = io.open(b, encoding="utf-8").read()
old = 'old = "            Mins(d2, d2, 1.0f, len);"'
assert tb.count(old) == 1
tb = tb.replace(old, 'old = "        Mins(tt, tt, 1.0f, cntAll);"', 1)
old2 = 't = t.replace(old, "            Mins(d2, d2, 0.0f, len);   // \u6545\u610f\u5f04\u574f\uff1a\u6307\u793a\u6052 0", 1)'
assert tb.count(old2) == 1
tb = tb.replace(old2, 't = t.replace(old, "        Mins(tt, tt, 0.0f, cntAll);   // watch", 1)', 1)
io.open(b, "w", encoding="utf-8", newline="\n").write(tb)
print("broken builder patched")
