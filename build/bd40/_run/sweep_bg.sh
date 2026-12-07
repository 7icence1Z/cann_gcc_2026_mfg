set +e
D=/workspace/dsh/wr/ab/cl_bg
mkdir -p $D
setsid bash /workspace/dsh/wr/ab_ubdeep/scripts/sweep.sh "$@" > $D/out.txt 2>&1 &
echo "LAUNCHED pid=$! out=$D/out.txt"
