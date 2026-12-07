import io
p = 'build/cb01/us4pa/cov.py'
s = io.open(p, encoding='utf-8').read()
a = ("if a.startswith('--bn='):\n"
     "    BNOV = int(a.split('=', 1)[1])\n"
     "    continue\n")
assert s.count(a) == 1
s = s.replace(a, ("if a.startswith('--bn='):\n"
                  "    BNOV = int(a.split('=', 1)[1])\n"
                  "    continue\n"))
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print(s.split('\n')[35:50])
