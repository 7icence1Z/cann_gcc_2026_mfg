import re
p="tools/experiment_plan.py"
s=open(p,encoding="utf-8").read()
s=s.replace("v180 = [p for r, w in rd if r.variant.startswith('v180') and w == 1]",
            "v180 = [r.prec for r, w in rd if r.variant.startswith('v180') and w == 1]")
s=s.replace("v169 = [p for r, w in rd if r.variant.startswith('v169') and w == 2]",
            "v169 = [r.prec for r, w in rd if r.variant.startswith('v169') and w == 2]")
s=s.replace("v115 = [p for r, w in rd if r.variant == 'v115-suffixlocal' and w == 2]",
            "v115 = [r.prec for r, w in rd if r.variant.startswith('v115') and w == 2]")
s=s.replace("low = [(r.variant, p) for r, w in rd if w == 2 and p is not None and p < 0.5]",
            "low = [(r.variant, r.prec) for r, w in rd if w == 2 and r.prec is not None and r.prec < 0.5]")
open(p,"w",encoding="utf-8",newline="\n").write(s)
print("patched")
