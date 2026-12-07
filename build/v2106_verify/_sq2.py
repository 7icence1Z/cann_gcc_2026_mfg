# -*- coding: utf-8 -*-
import io
BT = chr(96)
p = 'ops/radius/v2106-csr-runmerge-firstk/NOTES.md'
t = io.open(p, encoding='utf-8').read()
t = t.replace("'c1 6.940 / c2 6.770 / c3 71.575 / c4 447.125 / c5 199.641 / c6 218.748 / c7 7.393 / c8 7.027'",
              BT + 'c1 6.940 / c2 6.770 / c3 71.575 / c4 447.125 / c5 199.641 / c6 218.748 / c7 7.393 / c8 7.027' + BT)
t = t.replace("'python -X utf8 -B build/_prefire_check.py ops/radius/v2106-csr-runmerge-firstk --parent=ops/radius/v2104-combo-c3c6-csr'",
              BT + 'python -X utf8 -B build/_prefire_check.py ops/radius/v2106-csr-runmerge-firstk --parent=ops/radius/v2104-combo-c3c6-csr' + BT)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print("left =", t.count("'"), " bytes =", len(t.encode('utf-8')))
