import io, sys, re
sys.stdout.reconfigure(encoding="utf-8")
src = io.open(r"build/cb01/c6gate/_cov/_src_par.cpp", encoding="utf-8").read().split("\n")
# 找 CHUNK_FMT 与 CFMT 的实际位置
for i, l in enumerate(src):
    if "CHUNK_FMT" in l and "fprintf" in l:
        print("chunk probe at src L%d" % (i + 1))
        ci = i
    if "CFMT" in l and "fprintf" in l:
        print("core footer at src L%d" % (i + 1))
        mi = i
# 打印 chunk probe 前后 12 行
print("--- around chunk probe ---")
for i in range(ci - 12, ci + 3):
    print("%5d %s" % (i + 1, src[i]))
print("--- around core footer ---")
for i in range(mi - 8, mi + 3):
    print("%5d %s" % (i + 1, src[i]))
