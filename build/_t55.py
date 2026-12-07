# -*- coding: utf-8 -*-
import io, hashlib
P = r"build\laneprobe.py"
t = io.open(P, encoding="utf-8", newline="").read()
old = """        if lane > 0:
            cyc = us * 1800.0
            print('    => lane*0.156 = %.0f cycle ; 该格实测 %.0f cycle/核 (%.1f us) => 向量占 %.1f%%'
                  % (lane * 0.156, cyc, us, 100.0 * lane * 0.156 / cyc))"""
new = """        if lane > 0 and vec > 0:
            cyc = us * 1800.0                       # judge cycle budget PER CORE
            lpc = lane / float(BN)                  # lane-ops per core
            vpc = vec / float(BN)                   # vector instructions per core
            print('    => 每核 lane=%.0f 指令=%.0f ; lane*0.156=%.0f cycle vs 实测 %.0f cycle/核'
                  ' => 向量占 %.1f%% ; 每指令 %.1f cycle（其中 lane 工作 %.1f）'
                  % (lpc, vpc, lpc * 0.156, cyc, 100.0 * lpc * 0.156 / cyc,
                     cyc / vpc, lpc * 0.156 / vpc))"""
assert t.count(old) == 1
t = t.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(t)
b = io.open(P, "rb").read()
print("laneprobe.py bytes=%d lines=%d md5=%s" % (len(b), b.decode('utf-8').count("\n"), hashlib.md5(b).hexdigest()))
