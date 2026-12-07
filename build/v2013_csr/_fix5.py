import io

T = 'build/v2013_csr/test_csr40.py'
s = io.open(T, encoding='utf-8', newline='').read()
old = "\nsys.exit(main())\n"
new = "\nif __name__ == '__main__':\n    sys.exit(main())\n"
assert s.count(old) == 1
s = s.replace(old, new)
io.open(T, 'w', encoding='utf-8', newline='\n').write(s)

O = 'build/v2013_csr/_one.py'
o = io.open(O, encoding='utf-8', newline='').read()
old = """HERE = os.path.dirname(os.path.abspath(__file__))
sys.stdout.reconfigure(encoding='utf-8')"""
new = """HERE = os.path.dirname(os.path.abspath(__file__))
sys.stdout.reconfigure(encoding='utf-8')
import glob
import importlib.util
_spec = importlib.util.spec_from_file_location('t40', os.path.join(HERE, 'test_csr40.py'))
_t40 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_t40)"""
assert o.count(old) == 1
o = o.replace(old, new)
old = """    exe = os.path.join(HERE, '_csr40', '_%s.exe' % tag)"""
new = """    exe = _t40.compose(tag == 'B', tag)   # 先重编（保证跑的是当前内核）"""
assert o.count(old) == 1
o = o.replace(old, new)
old = """        print(tag, 'rc=%d' % p.returncode, (p.stdout or '').strip(), (p.stderr or '')[:300])"""
new = """        print(tag, 'rc=%d' % p.returncode, (p.stdout or '').strip())
        if p.stderr:
            print('   ERR', p.stderr.strip())"""
assert o.count(old) == 1
o = o.replace(old, new)
io.open(O, 'w', encoding='utf-8', newline='\n').write(o)
print('one.py now rebuilds')
