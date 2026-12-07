# -*- coding: utf-8 -*-
import pathlib, sys
p = pathlib.Path(sys.argv[1])
b = p.read_bytes()
print("bytes", len(b))
print("CR", b.count(b"\r"))
print("LF", b.count(b"\n"))
print("CRLF", b.count(b"\r\n"))
print("lone CR", b.count(b"\r") - b.count(b"\r\n"))
t = b.decode("utf-8")
print("split-n lines", len(t.split("\n")))
print("splitlines", len(t.splitlines()))
