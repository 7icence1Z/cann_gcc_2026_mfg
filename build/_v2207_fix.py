import io
p = "build/v2207_verify.py"
t = io.open(p, encoding="utf-8", newline="").read()
old = """            # ---- 反例 / 控制档：父包与本包都必须一次不进薄路径 ----
            if is_r0 or is_d3ctl:
                if direct != 0 or sA.get('direct', 0) != 0:
                    fail('%-24s bn=%d 反例/控制档应被入口拒绝（direct 父=%d 子=%d）'
                         % (name, bn, sA.get('direct', 0), direct))
                print('    %-24s bn=%-2d A==B:%-5s [入口拒绝/结构外] direct=0/0'
                      % (name, bn, same))
                continue"""
new = """            # ---- 反例 / 控制 / 结构外档：父包与本包都必须一次不进薄路径 ----
            if is_r0 or is_d3ctl or is_ms:
                why = 'ms 档结构外' if is_ms else '入口拒绝'
                if direct != 0 or sA.get('direct', 0) != 0:
                    fail('%-24s bn=%d %s档应一次不进薄路径（direct 父=%d 子=%d）'
                         % (name, bn, why, sA.get('direct', 0), direct))
                print('    %-24s bn=%-2d A==B:%-5s [%s] direct=0/0（本包在此形状休眠）'
                      % (name, bn, same, why))
                continue"""
assert t.count(old) == 1
t = t.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("patched")
