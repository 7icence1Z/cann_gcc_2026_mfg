import io
P = "tools/radius_ref.py"
s = io.open(P, encoding="utf-8").read()
s = s.replace('chk("18 格两两可分辨"', 'chk("%d 格两两可分辨" % len(names)')
s = s.replace('print("[5] 矩阵可分辨性：任意两格必须在某用例上不同")',
              'print("[5] 矩阵可分辨性：任意两格必须在某用例上不同")')
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("标签已改为动态计数")
