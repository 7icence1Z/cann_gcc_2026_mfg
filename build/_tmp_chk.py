import io,os,sys
sys.path.insert(0,os.path.abspath("build"))
sys.stdout.reconfigure(encoding="utf-8")
HERE=os.path.abspath("build")
src=io.open(os.path.join(HERE,"_suite_vec.py"),encoding="utf-8").read().replace("sys.exit(main())","pass")
ns={"__name__":"_c","__file__":os.path.join(HERE,"_suite_vec.py")}
exec(compile(src,"x","exec"),ns)
ab=ns["ab"]
core=ab.SIM.extract_core(os.path.join("ops","radius","v2158-us4-deep","op_kernel","radius.cpp"))
print("len",len(core))
for a in ["const int64_t nq = qs1 - qs0;","return false;","if (nq > 16)","const int64_t sLo = qs0 * kk;","G1-PASS","if ((kk8 != kk) &&"]:
    print(repr(a), core.count(a))
i=core.find("RadiusSmallDirect")
print(core[i-200:i+900])
