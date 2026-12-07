import io, re
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
raw = io.open(P, encoding="utf-8", newline="").read()
L = raw.split("\n")
print("lines:", len(L), " bytes-utf8:", len(raw.encode("utf-8")))
# find the CSR region
for i, s in enumerate(L, 1):
    t = s.strip()
    if re.match(r'^(__aicore__|inline|template|static)?.*\b(RadiusGlobalCSR|RadiusCsrUB|RadiusCsr\w*)\s*\(', t) or ('RadiusGlobalCSR' in t and ('void' in t or 'bool' in t or 'for' not in t)):
        if len(t) < 200:
            print("%5d %s" % (i, s.rstrip()))
