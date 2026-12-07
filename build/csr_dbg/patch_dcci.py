import sys

p = sys.argv[1]
s = open(p, encoding='utf-8').read()
anchor = "    syncAll();\n    DataCopyPad(u.dd, gCN[(uint32_t)q0],"
ins = ("    DataCacheCleanAndInvalid<float, CacheLine::SINGLE_CACHE_LINE, DcciDst::CACHELINE_OUT>(gCN);\n"
       + anchor)
n = s.count(anchor)
if n != 1:
    print("PATCH_FAIL count", n)
    sys.exit(1)
s = s.replace(anchor, ins)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
print("PATCH_OK dcci crlf", s.count('\r\n'), "cmds", s.count("DataCacheCleanAndInvalid"))
