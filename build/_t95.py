# -*- coding: utf-8 -*-
import io, hashlib
P = r"build\DOCTRINE_1204.md"
HEAD = u"""# DOCTRINE_1204 —— 本夜（12-03 19:00 → 12-04）换来的仪器与决策纪律

> 只写**会被重复踩的坑**和**能复用的做法**。每条都注明是哪个包、哪一发、哪个字段换来的。
> 状态截面与炮次台账见 `build/OVERNIGHT_1204_STATUS.md`；读数与判决见 `build/VERDICTS_1204.md`。

"""
SEC = io.open(r"build\_doctrine_sec.txt", encoding="utf-8", newline="").read()
b = (HEAD + SEC).encode("utf-8")
io.open(P, "wb").write(b)
tt = io.open(P, encoding="utf-8", newline="").read()
print("%s  %d B  %d 行  CRLF=%d FFFD=%d ctrl=%d md5=%s"
      % (P, len(b), tt.count("\n"), tt.count("\r\n"), tt.count("\ufffd"),
         sum(1 for c in tt if ord(c) < 32 and c not in "\n\t"), hashlib.md5(b).hexdigest()))
