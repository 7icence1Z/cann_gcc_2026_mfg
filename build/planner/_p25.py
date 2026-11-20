p="tools/semlib.py"
s=open(p,encoding="utf-8").read()
s=s.replace("def refute(cands, variants, readings, fam=None, probe_facts=True, mc=True,\n           slack=1.0 / 160.0, log=None):",
            "def refute(cands, variants, readings, fam=None, probe_facts=True, mc=True,\n           slack=1.0 / 160.0, mc_min=0.02, log=None):")
open(p,"w",encoding="utf-8",newline="\n").write(s)
print("mc_min" in s)
