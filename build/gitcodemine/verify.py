import hashlib, sys, re
p = r"D:\cann_gcc_2026_mfg\build\gitcodemine\REPORT.md"
b = open(p, "rb").read()
t = b.decode("utf-8")

crlf = b.count(b"\r\n")
bare_cr = b.count(b"\r") - crlf
ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"]
fffd = t.count("\ufffd")
lines = t.count("\n") + (0 if t.endswith("\n") else 1)

print("bytes      :", len(b))
print("lines      :", lines)
print("md5        :", hashlib.md5(b).hexdigest())
print("CRLF       :", crlf)
print("bare CR    :", bare_cr)
print("ctrl chars :", len(ctrl), ctrl[:20])
print("U+FFFD     :", fffd)

assert crlf == 0, "CRLF present"
assert bare_cr == 0, "bare CR present"
assert not ctrl, "control chars present"
assert fffd == 0, "replacement char present"

# sanity: no leaked credential from third-party SOP
for bad in ["Zmd070709", "3347380073", "password"]:
    assert bad not in t, "LEAK: " + bad
print("leak check : OK")

# every URL cited must have been fetched; count them
urls = sorted(set(re.findall(r"https?://[^\s>)\]]+", t)))
print("distinct URLs:", len(urls))
print("ASSERTIONS PASSED")
