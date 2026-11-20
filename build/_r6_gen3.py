import pathlib
d = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\devlab\research\c6")
src = pathlib.Path(r"D:\cann_gcc_2026_mfg\ops\radius\v374-vecidx\op_kernel\radius.cpp").read_text(encoding="utf-8")
for kb in (40, 70, 101):
    v = "#!/bin/bash\ncat > /tmp/c%d.txt <<'EEOF'\n" % kb + src[:kb*1000] + "\nEEOF\nwc -c /tmp/c%d.txt\n" % kb
    (d / ("r6_t_c%d.sh" % kb)).write_text(v, encoding="utf-8", newline="\n")
    print(kb, len(v))
