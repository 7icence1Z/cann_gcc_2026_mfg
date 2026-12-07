import sys

p = sys.argv[1]
mode = sys.argv[2]
s = open(p, encoding='utf-8').read()
G = "        Gather(B, A, iP.template ReinterpretCast<uint32_t>(), 0u, n8);"
SV = "iP.SetValue((uint32_t)p, (int32_t)(c8 * 4)); }"
ok = True
if mode == 'G1':
    if s.count(G) != 1:
        ok = False
    s = s.replace(G, "        Adds(B, A, 0.0f, n8);")
elif mode == 'G2':
    if s.count(SV) != 1:
        ok = False
    s = s.replace(SV, "iP.SetValue((uint32_t)p, (int32_t)0); }")
else:
    ok = False
if not ok:
    print("PATCH_FAIL", mode, s.count(G), s.count(SV))
    sys.exit(1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
print("PATCH_OK", mode, "crlf", s.count('\r\n'))
