import io
p = 'FACTS.md'
t = io.open(p, encoding='utf-8', newline='').read()
NL = chr(10)

a = '\u957f\u5ea6"\u3002**' + NL + '**\u26a0\ufe0f \u53e3\u5f84\u6f84\u6e05'
if t.count(a) == 1:
    t = t.replace(a, '\u957f\u5ea6"\u3002**' + NL + NL + '**\u26a0\ufe0f \u53e3\u5f84\u6f84\u6e05', 1)
    print('blank added')
else:
    print('a count =', t.count(a))

b = '\u00a723 \u2462\uff09\u3002' + NL + NL + NL + '\u26a0\ufe0f \u00a716.2 \u91cc\u90a3\u4e2a'
if t.count(b) == 1:
    t = t.replace(b, '\u00a723 \u2462\uff09\u3002' + NL + NL + '\u26a0\ufe0f \u00a716.2 \u91cc\u90a3\u4e2a', 1)
    print('triple collapsed')
else:
    print('b count =', t.count(b))

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
