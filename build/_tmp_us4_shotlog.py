# -*- coding: utf-8 -*-
"""只读：shotlog 里 µs 四格的时间序列 + 对应包的 RadiusSmallDirect md5"""
import os, re, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, "ops", "radius")
LOG = os.path.join(ROOT, "build", "shotlog.tsv")


def read(p):
    with open(p, "rb") as f:
        t = f.read().decode("utf-8", "replace")
    return t.replace("\r\n", "\n").replace("\r", "\n")


def us4_md5(pkg):
    for cand in (pkg, None):
        pass
    kp = os.path.join(OPS, pkg, "op_kernel", "radius.cpp")
    if not os.path.exists(kp) or not os.path.isdir(os.path.join(OPS, pkg)):
        return None, None
    t = read(kp)
    i = t.find("bool RadiusSmallDirect(")
    if i < 0:
        return None, None
    i = t.rfind("\n", 0, i) + 1
    j = t.find("{", i)
    d = 0
    k = j
    while k < len(t):
        if t[k] == "{":
            d += 1
        elif t[k] == "}":
            d -= 1
            if d == 0:
                break
        k += 1
    body = t[i:k + 1]
    return hashlib.md5(body.encode("utf-8")).hexdigest()[:10], body.count("\n") + 1


F = r"-?\d+(?:\.\d+)?"
rows = []
with open(LOG, "rb") as f:
    for raw in f.read().decode("utf-8", "replace").split("\n"):
        line = raw.rstrip("\r")
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        nums = []
        start = -1
        for idx, c in enumerate(cols):
            c2 = c.strip()
            if re.fullmatch(F, c2):
                try:
                    nums.append((idx, float(c2)))
                except ValueError:
                    pass
        # 找连续 8 个数字列
        cells = None
        for a in range(0, max(0, len(nums) - 7)):
            seq = nums[a:a + 8]
            if seq[-1][0] - seq[0][0] == 7:
                cells = [v for _, v in seq]
                break
        if cells is None:
            continue
        # variant / sid / score
        var = None
        sid = None
        score = None
        for c in cols:
            c2 = c.strip()
            if re.match(r"^v\d{3,4}-", c2):
                var = c2
                break
        for c in cols:
            c2 = c.strip()
            if re.fullmatch(r"6b[0-9a-f]{20,}", c2):
                sid = c2
                break
        # score = µs 格之前的最后一个数字列
        nums_before = [v for i, v in nums if cells and i < [i2 for i2, _ in nums if True][0]]
        for i, v in nums:
            if v > 5.0 and v < 100.0 and re.fullmatch(F, cols[i].strip()) and i > 2:
                score = v
        rows.append((var, sid, cells, line))

print("含 8 格读数的台账行：%d" % len(rows))
print()
print("%-28s %-6s %8s %8s %8s %8s   %-11s %s" % ("variant", "sid8", "c1", "c2", "c7", "c8", "us4md5", "行数"))
print("-" * 110)
seen = set()
for var, sid, cells, line in rows:
    if not var:
        continue
    key = (var, tuple(cells[:2]))
    if key in seen:
        continue
    seen.add(key)
    h, n = us4_md5(var) if var else (None, None)
    if h is None:
        # 尝试前缀匹配
        cand = [d for d in os.listdir(OPS) if var and (d.startswith(var) or var.startswith(d))]
        if cand:
            cand.sort(key=len, reverse=True)
            h, n = us4_md5(cand[0])
    print("%-28s %-6s %8.3f %8.3f %8.3f %8.3f   %-11s %s" %
          (var[:28], (sid or "?")[-8:], cells[0], cells[1], cells[6], cells[7],
           h or "-", n or ""))
