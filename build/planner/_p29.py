p="tools/experiment_plan.py"
s=open(p,encoding="utf-8").read()
s=s.replace("'%.4f:%d格' % (k, len(best.classes[k]))","'≈%.3f:%d格' % (k, len(best.classes[k]))")
s=s.replace("rep('    若读 %.4f 则留 {%s}%s'","rep('    若读 ≈%.3f 则留 {%s}%s'")
s=s.replace("rep('  %.4f（%d 格）：%s' % (k,","rep('  ≈%.3f（%d 格）：%s' % (k,")
open(p,"w",encoding="utf-8",newline="\n").write(s)
print("ok")
