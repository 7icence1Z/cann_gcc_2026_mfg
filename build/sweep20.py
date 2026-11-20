import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
print("=== hostsim 策略脚手架（policy 5/6 + seg/rm 赋值）===")
for n, l in enumerate(L, 1):
    if ("policy" in l.lower() and ("==" in l or "pxwin" in l)) or "a.seg" in l or "a.ignSame" in l or "openr" in l or "__SEG_ASSIGN__" in l:
        print(f"{n}: {l[:150]}")
