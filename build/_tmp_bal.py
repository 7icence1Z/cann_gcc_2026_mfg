import io
for p in ['ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp']:
    t=io.open(p,'r',encoding='utf-8',newline='').read()
    print(p, 'brace', t.count('{'), t.count('}'), 'paren', t.count('('), t.count(')'))
