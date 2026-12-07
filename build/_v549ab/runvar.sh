#!/bin/bash
# runvar.sh —— 输入多样性批次（c3 形，全部带 oracle），串行跑
#   优先级按 lead：dup（点重合 d2==0）、bigr（r=2 顶满 K）先跑，然后 thin/tiny/far/k4/n4097，最后 ign=1
set +e
R=/workspace/dsh/wr/ab
cd $R

echo "########## 1) 点重合 dup=0.3 + r=2.0 顶满 ##########"
bash $R/rep_all.sh v574 20 c3o950dup c3o950bigr

echo "########## 2) 稀疏类：thin(32% 活槽) / tiny(0.2%) / far(半空) / K=4 / n=4097 ##########"
bash $R/rep_all.sh v574 10 c3o950thin c3o950tiny c3o950far c3o950k4 c3o950n4097

echo "########## 3) ign=1（本地从未跑过的 c3 形）##########"
IGN=1 bash $R/rep_all.sh v574 20 c3o950ign
echo "########## runvar DONE ##########"
