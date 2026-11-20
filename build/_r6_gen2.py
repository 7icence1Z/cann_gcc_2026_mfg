import pathlib
d = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\devlab\research\c6")
src = pathlib.Path(r"D:\cann_gcc_2026_mfg\ops\radius\v374-vecidx\op_kernel\radius.cpp").read_text(encoding="utf-8")
cases = {
 "r6_t_tok.sh": "#!/bin/bash\necho A token B\n",
 "r6_t_chn.sh": "#!/bin/bash\n# 中文注释测试：造表、压实、命中\n echo B\n",
 "r6_t_head.sh": "#!/bin/bash\ncat > /tmp/h.txt <<'EEOF'\n" + src[:20000] + "\nEEOF\nwc -c /tmp/h.txt\n",
 "r6_t_mid.sh": "#!/bin/bash\ncat > /tmp/m.txt <<'EEOF'\n" + src[30000:50000] + "\nEEOF\nwc -c /tmp/m.txt\n",
}
for k, v in cases.items():
    (d / k).write_text(v, encoding="utf-8", newline="\n")
    print(k, len(v))
