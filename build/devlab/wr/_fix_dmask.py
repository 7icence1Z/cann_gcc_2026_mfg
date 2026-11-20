import io

p = 'build/devlab/wr/driver.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

pairs = [
    ('    int dmask = (argc > 4) ? atoi(argv[4]) : 15;',
     '    long long dmask = (argc > 4) ? atoll(argv[4]) : 15;'),
    ('printf("VARIANT=%s MD5=%s D=3 reps=%d dmask=%d\\n", variant, md5, reps, dmask);',
     'printf("VARIANT=%s MD5=%s D=3 reps=%d dmask=%lld\\n", variant, md5, reps, dmask);'),
    ('    for (int d = 0; d < 31; ++d) { if (dmask & (1 << d)) { dl[nd++] = d; } }',
     '    for (int d = 0; d < 63; ++d) { if ((unsigned long long)dmask & (1ULL << d)) { dl[nd++] = d; } }'),
]
for a, b in pairs:
    assert s.count(a) == 1, (a, s.count(a))
    s = s.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('OK driver dmask -> 64 bit', len(s), 'B')
