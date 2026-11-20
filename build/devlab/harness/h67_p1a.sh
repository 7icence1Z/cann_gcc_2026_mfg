#!/bin/bash
# h67 — P1a: install the already-built v374 (so P2 is hot), then launch the v376-tailfill build.
set +e
echo "########## install v374-vecidx ##########"
bash /workspace/dsh/scripts/h64_install.sh /workspace/dsh/variants/v374-vecidx
echo
echo "########## build v376-tailfill ##########"
bash /workspace/dsh/scripts/h68_build_v376.sh
