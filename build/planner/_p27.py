p="tools/semlib.py"
s=open(p,encoding="utf-8").read()
s=s.replace("def refute(cands, variants, readings, fam=None, probe_facts=True, mc=True,\n           slack=1.0 / 160.0, mc_min=0.02, log=None):",
            "def refute(cands, variants, readings, fam=None, probe_facts=True, mc=True,\n           slack=1.0 / 160.0, mc_min=0.02, fill_filter=True, log=None):")
s=s.replace("                iv = _pair_interval(c, v, fam, cache, slack)",
            "                iv = _pair_interval(c, v, fam, cache, slack, fill_filter=fill_filter)")
open(p,"w",encoding="utf-8",newline="\n").write(s)
print("ok")
