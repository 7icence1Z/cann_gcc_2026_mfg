import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'ops/radius/v2111-us4-c2c8-segrot/NOTES.md'
BT = chr(96)
t = io.open(p, encoding='utf-8', newline='').read()
n0 = t.count(chr(92) + BT)
t = t.replace(chr(92) + BT, BT)
t = t.replace('PIPE_BARRIER(PIPE_ALL)', 'PipeBarrier<PIPE_ALL>()')
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('去转义反引号 %d 处; CR=%d; 行数=%d; 残留=%d' % (n0, t.count(chr(13)), t.count(chr(10)), t.count(chr(92)+BT)))