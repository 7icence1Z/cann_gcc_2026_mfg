import io, os, shutil
from pathlib import Path
h = Path("tools/radius_hostsim.py")
t = io.open(h, encoding="utf-8").read()
if "G_POLICY == 20" not in t:
    # 1) 策略表加 20
    old = "'suffixlocal': 16,"
    assert t.count(old) == 1
    t = t.replace(old, "'suffixlocal': 16, 'localgate': 20,", 1)
    old = "'suffixlocal'"
    # 2) choices 列表
    import re
    m = re.search(r"choices=\[[^\]]*\]", t)
    s = m.group(0)
    assert "'suffixlocal'" in s
    t = t.replace(s, s.replace("'suffixlocal'", "'suffixlocal', 'localgate'"), 1)
    # 3) 窗口/剔除分支：与 16 同
    old = "    case 16: win = 1; rm = c.ign; openr = true; rmlocal = true; break;  // [v115] [px[b], N) + \u6279\u5185\u53f7\u5254\u9664"
    assert t.count(old) == 1, "case16"
    t = t.replace(old, old + "\n    case 20: win = 1; rm = c.ign; openr = true; rmlocal = true; break;  // [v126] \u540c v115\uff0c\u4f46\u5254\u9664\u53ea\u5728 bx>1&&by>1&&bx!=by \u65f6\u751f\u6548", 1)
    # 4) ignSame 白名单加 20
    old = "G_POLICY == 15 || G_POLICY == 16)"
    assert t.count(old) == 1
    t = t.replace(old, "G_POLICY == 15 || G_POLICY == 16 || G_POLICY == 20)", 1)
    # 5) 顺序安全的门控行（紧跟 a.by 赋值）
    old = "a.by = G_SEG ? (int64_t)c.py.size() - 1 : c.B;"
    assert t.count(old) == 1
    t = t.replace(old, old + "\n    if (G_POLICY == 20) a.ignSame = a.ignSame && (a.bx > 1) && (a.by > 1) && (a.bx != a.by);   // [v126] \u53ea\u5728\u591a\u6279\u4e14 bx!=by \u65f6\u5254\u9664", 1)
    io.open(h, "w", encoding="utf-8", newline="\n").write(t)
    print("hostsim \u52a0 policy 20 OK", os.path.getsize(h))
else:
    print("policy 20 \u5df2\u5b58\u5728")
# ---- v126 ----
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v126-localgate")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
old = "        args_.ignSame = false;"
assert t.count(old) == 1
t = t.replace(old, "        args_.ignSame = (td.ignoreSame != 0u) && (td.bx > 1u) && (td.by > 1u) && (td.bx != td.by);   // [v126] \u5951\u7ea6\u5254\u9664\u5f00\u5173\uff0c\u4f46\u4ec5\u5728\u7528\u4f8b 2 \u5f62\u6001\uff08\u591a\u6279\u4e14 bx!=by\uff09\u751f\u6548\uff0c\u4fdd\u8bc1\u7528\u4f8b 1 \u9010\u4f4d\u4e0d\u53d8", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v126 bytes:", os.path.getsize(k))
