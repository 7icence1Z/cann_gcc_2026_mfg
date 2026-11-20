import io
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n, l in enumerate(s, 1):
    if "closedlocal" in l or "closedg" in l or "localgate" in l:
        print(f"{n}: {l[:150]}")
