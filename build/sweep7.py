import io
s = io.open("build/mk_v110.py", encoding="utf-8").read()
print("=== mk_v110.py 前 40 行 ===")
for n, l in enumerate(s.splitlines()[:40], 1):
    print(f"{n}: {l[:150]}")
print()
print("=== 关键锚点/断言 ===")
for n, l in enumerate(s.splitlines(), 1):
    ls = l.strip()
    if ls.startswith("assert") or "VEC_BLOCK" in ls or "replace(" in ls or "SRC" in ls or "copy" in ls:
        print(f"{n}: {l[:160]}")
