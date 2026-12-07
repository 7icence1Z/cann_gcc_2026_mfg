cd /workspace/dsh/wr/ab_ubdeep/msp || exit 1
R=/workspace/dsh/wr/ab
python3 gen_msp.py $R/fx_mspA 4096 64 16384 2 0.097677 fp32
python3 gen_msp.py $R/fx_mspB 4096 64 16384 2 0.044077 fp32
python3 gen_msp.py $R/fx_mspC 4096 64 16384 2 0.035267 fp32
python3 gen_msp.py $R/fx_mspD 4096 64 8192 2 0.062325 fp32
python3 gen_msp.py $R/fx_mspE 4096 64 16384 3 0.044077 fp16
echo GENALL_DONE
