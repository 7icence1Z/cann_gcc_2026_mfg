import subprocess
import sys

p = 'harness.cpp'
s = open(p, encoding='utf-8', newline='').read()
if 'TRACE main-start' not in s:
    s = s.replace('int main() {\n', 'int main() {\n    fprintf(stderr, "TRACE main-start\\n");\n', 1)
    s = s.replace('    check_half_all();\n',
                  '    fprintf(stderr, "TRACE before half\\n");\n    check_half_all();\n    fprintf(stderr, "TRACE after half\\n");\n', 1)
    s = s.replace('    printf("sweep: %d shapes x 4 bn, cumulative failures=%d\\n", sweep, g_fail);',
                  '    fprintf(stderr, "TRACE after sweep\\n");\n    printf("sweep: %d shapes x 4 bn, cumulative failures=%d\\n", sweep, g_fail);', 1)
    s = s.replace('    printf("[B] bx != by',
                  '    fprintf(stderr, "TRACE before B\\n");\n    printf("[B] bx != by', 1)
    s = s.replace('    printf("[C] degenerate',
                  '    fprintf(stderr, "TRACE before C\\n");\n    printf("[C] degenerate', 1)
    s = s.replace('    printf("[D] d2 == r*r',
                  '    fprintf(stderr, "TRACE before D\\n");\n    printf("[D] d2 == r*r', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
b = open(p, 'rb').read()
assert b'\r\n' not in b and b'\x0b' not in b
print('patched, traces =', s.count('TRACE'))
r = subprocess.run(['g++', '-O1', '-std=c++17', '-o', 'harness.exe', 'harness.cpp'],
                   capture_output=True, text=True)
if r.returncode != 0:
    print(r.stdout)
    print(r.stderr)
    sys.exit(1)
r = subprocess.run(['harness.exe'], capture_output=True, text=True)
print('--- stdout ---')
print(r.stdout)
print('--- stderr ---')
print(r.stderr)
print('returncode =', r.returncode)
