set +e
S=/workspace/dsh/scripts/lay_ab.sh
bash $S c8n1024 8 30 v511-f2cast v557-lay-swap
bash $S c7n1024 8 30 v511-f2cast v557-lay-swap
bash $S c8n1880 8 30 v511-f2cast v561-lay-align64
