import io
d='build/research/2dtile/_suite/'
A=io.open(d+'v622b-prefetch.ign-d2-n1025.A.txt',encoding='utf-8').read()
B=io.open(d+'v622b-prefetch.ign-d2-n1025.B.txt',encoding='utf-8').read()
a=A.encode(); b=B.encode()
p=next(i for i in range(min(len(a),len(b))) if a[i]!=b[i])
print('first byte diff at',p)
# token index at that byte offset (row0 line)
head=A.split('\n')
off=len(head[0])+1
toks=head[1].split()
c=off
for i,t in enumerate(toks):
    c+=len(t)+1
    if c>p: print('token idx',i,'-> query',i//16,'c',i%16,'token',t); break
print('E=',head[0])
