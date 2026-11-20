# -*- coding: utf-8 -*-
import io
p = r'D:\cann_gcc_2026_mfg\build\devlab\slim\full_census.py'
s = io.open(p, encoding='utf-8', newline='').read()
a = '\n\nmain()\n'
assert s.endswith(a), repr(s[-40:])
s = s[:-len(a)] + "\n\nif __name__ == '__main__':\n    main()\n"
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
