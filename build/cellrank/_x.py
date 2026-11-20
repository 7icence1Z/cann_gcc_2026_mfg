import json, os
HERE = r"D:\cann_gcc_2026_mfg\build\cellrank"
sw = json.load(open(os.path.join(HERE, "topo_sweep.json"), encoding="utf-8"))["rows"]
names = ["full-attr-global-scan","full-attrlocal-global-scan","full-attrlocal-local-scan",
         "closed-attr-global-scan","closed-attrlocal-global-scan","closed-attrlocal-local-scan",
         "suffix-attr-global-scan","suffix-attrlocal-global-scan","suffix-attrlocal-local-scan"]
print("全部 %d 个拓扑（不筛填充）上，9 个单批幸存格的 agree 分布：" % len(sw))
print("%-34s %7s %7s %7s %6s %6s %6s" % ("cell","min","max","mean","[.39,.70]","[.55,.65]","<0.50"))
for nm in names:
    a = [r["agree"][nm] for r in sw]
    f = [r["fill_closed"] if nm.startswith("closed") else r["fill_suffix"] for r in sw]
    nb = sum(1 for x in a if 0.39 <= x <= 0.70)
    nc = sum(1 for x in a if 0.55 <= x <= 0.65)
    nl = sum(1 for x in a if x < 0.50)
    print("%-34s %7.3f %7.3f %7.3f %6s %6s %6s" % (nm, min(a), max(a), sum(a)/len(a),
          "%d/%d"%(nb,len(a)), "%d/%d"%(nc,len(a)), "%d/%d"%(nl,len(a))))
sub = [r for r in sw if 18.0 <= r["fill_suffix"] <= 26.0 and 12.0 <= r["fill_closed"] <= 17.5]
print("\n只留填充自洽的 %d 个拓扑：" % len(sub))
for nm in names:
    a = [r["agree"][nm] for r in sub]
    nb = sum(1 for x in a if 0.39 <= x <= 0.70); nc = sum(1 for x in a if 0.55 <= x <= 0.65)
    nl = sum(1 for x in a if x < 0.50)
    print("%-34s %7.3f %7.3f %7.3f %6s %6s %6s" % (nm, min(a), max(a), sum(a)/len(a),
          "%d/%d"%(nb,len(a)), "%d/%d"%(nc,len(a)), "%d/%d"%(nl,len(a))))
