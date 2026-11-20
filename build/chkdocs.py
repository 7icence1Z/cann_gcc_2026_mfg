import io
s = io.open("ops/radius/SHOTS.md", encoding="utf-8").read()
L = s.splitlines()
print("SHOTS.md lines:", len(L))
for l in L[:8]: print("  ", l[:120])
print("  ...")
for l in L[-8:]: print("  ", l[:120])
print()
import subprocess
print(subprocess.run(["git","ls-files","tools"], capture_output=True, text=True).stdout)
