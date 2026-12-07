set +e
S=/workspace/dsh/scripts/lay_ab.sh
bash $S c4sh 3 20 v511-f2cast v558-lay-nigrid
bash $S c5sh 3 20 v511-f2cast v558-lay-nigrid
bash $S long2 3 20 v511-f2cast v563-lay-novg-nig
echo M2DONE
