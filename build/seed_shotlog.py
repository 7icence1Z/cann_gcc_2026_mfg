import io, os
LOG = "build/shotlog.tsv"
HEAD = "# time(+08:00)\tvariant\tsid\tcase1\tcase2\tnote\n"
if not os.path.exists(LOG):
    io.open(LOG, "w", encoding="utf-8", newline="\n").write(HEAD)
io.open(LOG, "a", encoding="utf-8", newline="\n").write(
    "2026-11-17T11:36:00+0800\tv163-structread\t6afbca8c6bd0f9be37b0b4de\tPass 49.559us\t0.0625\tV=2100 if E=2400 => out of bound[1024,2047] => E2 != 2400\n")
print(io.open(LOG, encoding="utf-8").read())
