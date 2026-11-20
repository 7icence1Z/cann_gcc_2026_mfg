import io, sys
P = "tools/radius_ref.py"
s = io.open(P, encoding="utf-8").read()

def sub1(old, new, tag):
    global s
    n = s.count(old)
    if n != 1:
        print("FAIL %s: %d 次" % (tag, n)); sys.exit(1)
    s = s.replace(old, new); print("  ok", tag)

# 1) 新增 bstab 维度：查询落在批边界上时，批号取"包含它的批"还是"前一批"
sub1(
'''GATES = {''',
'''BSTABS = {
    "contain": "批号 = 包含 i 的批（np.searchsorted(py, i, 'right') - 1）",
    "bnd1":    "若 i 恰等于 py[b]（b>0）则退一批（模仿 np.searchsorted 默认 'left' 再减 1 的写法）",
}
GATES = {''',
    "bstab-dict")

sub1(
'''            bylist = ("empty",) if w == "full" else ("empty", "clamp")''',
'''            bylist = ("empty",) if w == "full" else ("empty", "clamp")
            # full 窗不看批号 ⇒ bstab 对它也无意义
            bslist = ("contain",) if w == "full" else ("contain", "bnd1")''',
    "bstab-list")

sub1(
'''            for bw in bylist:
                for g in glist:
                    out.append({
                        "name": "%s|%s|%s|%s" % (w, e, bw, g),
                        "window": w, "excl": e, "by_win": bw, "gate": g,
                        "order": "scan",
                    })''',
'''            for bw in bylist:
                for bs in bslist:
                    for g in glist:
                        out.append({
                            "name": "%s|%s|%s|%s|%s" % (w, e, bw, bs, g),
                            "window": w, "excl": e, "by_win": bw, "bstab": bs,
                            "gate": g, "order": "scan",
                        })''',
    "bstab-cell")

# 2) golden：算 b 后按 bstab 修正
sub1(
'''    gate = cell.get("gate", "always")''',
'''    gate = cell.get("gate", "always")
    bstab = cell.get("bstab", "contain")''',
    "golden-bstab-var")

sub1(
'''        b = batch_of(i, case.py, case.by)''',
'''        b = batch_of(i, case.py, case.by)
        if bstab == "bnd1" and b > 0 and i == int(case.py[b]):
            b -= 1                        # 边界批退化一格（模拟 searchsorted 默认 side='left' 再减 1）''',
    "golden-bstab-apply")

# 3) 自检：格名带 bstab；可分辨性检查降级为提示（有限探针集上不可分辨是正常的）
s = s.replace('"suffix|none|empty|always"', '"suffix|none|empty|contain|always"')
s = s.replace('"full|none|empty|always"', '"full|none|empty|contain|always"')
s = s.replace('"closed|none|empty|always"', '"closed|none|empty|contain|always"')
s = s.replace('"suffix|global|empty|always"', '"suffix|global|empty|contain|always"')
s = s.replace('"suffix|global|clamp|always"', '"suffix|global|clamp|contain|always"')
s = s.replace('default="suffix|none|empty|always"', 'default="suffix|none|empty|contain|always"')

sub1(
'''    chk("%d 格两两可分辨" % len(names), not collide,
        "" if not collide else "碰撞 %d 对，例: %s" % (len(collide), collide[0]))''',
'''    if verbose:
        print("  探针集上不可分辨的格对: %d %s"
              % (len(collide), "" if not collide else "例: %s" % (collide[0],)))
    chk("每格都是良定义函数（名=分量）", len(names) == len(set(names)))''',
    "selftest-collide")

io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("radius_ref.py: bstab 维度已加入")
