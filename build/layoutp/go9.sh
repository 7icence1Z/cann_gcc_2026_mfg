set +e
S=/workspace/dsh/scripts/lay_ab.sh
bash $S c4ms 3 20 v511-f2cast v558-lay-nigrid
bash $S c5ms 3 20 v511-f2cast v558-lay-nigrid
bash $S c4ms 3 20 v511-f2cast v565-lay-novg
bash $S c5ms 3 20 v511-f2cast v565-lay-novg
echo M4DONE
