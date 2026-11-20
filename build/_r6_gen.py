import pathlib
d = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\devlab\research\c6")
for kb in (8, 24, 48, 72, 96):
    body = "".join("echo line%05d of filler\n" % i for i in range(kb * 1024 // 24))
    (d / ("r6_sz%d.sh" % kb)).write_text(
        "#!/bin/bash\nset +e\necho START-%d\n%s\necho END-%d\n" % (kb, body, kb), encoding="utf-8", newline="\n")
    print(kb, (d / ("r6_sz%d.sh" % kb)).stat().st_size)
