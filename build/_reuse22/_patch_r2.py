# -*- coding: utf-8 -*-
import pathlib
p = pathlib.Path('build/_reuse22/driver_r.cpp')
s = p.read_text(encoding='utf-8')
s = s.replace('//   mode = seq  : 全部相位（默认；reps = 热调次数）',
              '//   [r2] [fx2]  : 相位 F 换 shape 用的 r（缺省 = r；两个 fixture 密度不同，必须各给各的 r）')
s = s.replace('    double r;\n    int reps;', '    double r, r2;\n    int reps;')
s = s.replace('    A.bindir2 = (argc > 13) ? argv[13] : nullptr;',
              '    A.bindir2 = (argc > 13) ? argv[13] : nullptr;\n'
              '    A.r2 = (argc > 14) ? atof(argv[14]) : A.r;')
s = s.replace('aclnnRadiusGetWorkspaceSize(tx3, ty, tpx3, tpy, A.r, A.K',
              'aclnnRadiusGetWorkspaceSize(tx3, ty, tpx3, tpy, A.r2, A.K')
s = s.replace('    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g reps',
              '    printf("shape m=%ld K=%ld n=%ld D=%ld r=%g r2=%g reps')
s = s.replace('A.r, A.reps, argv[9], A.bx, A.by, A.n2);',
              'A.r, A.r2, A.reps, argv[9], A.bx, A.by, A.n2);')
s = s.replace('usage: driver_r <seq|cold> m K n D r reps bindir fp32|fp16 [bx] [by] [n2] [bindir2]',
              'usage: driver_r <seq|cold> m K n D r reps bindir fp32|fp16 [bx] [by] [n2] [bindir2] [r2]')
p.write_text(s, encoding='utf-8')
print('A.r2 refs =', s.count('A.r2'))
print('r2 decl  =', 'double r, r2;' in s)
