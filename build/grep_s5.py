import io
s = io.open("tools/pre_submit.py", encoding="utf-8").read().splitlines()
for i, ln in enumerate(s, 1):
    if "S5" in ln or ("\u9884\u671f" in ln and "NOTES" in ln) or "\u8bfb\u6cd5" in ln:
        print("%4d|%s" % (i, ln))
