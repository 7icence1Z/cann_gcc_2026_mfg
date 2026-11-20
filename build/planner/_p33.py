L=open("build/planner/_plan5.txt",encoding="utf-8").read().splitlines()
open("build/planner/_p5.txt","w",encoding="utf-8",newline="\n").write("\n".join(L[:36])+"\n")
print(len(L))
