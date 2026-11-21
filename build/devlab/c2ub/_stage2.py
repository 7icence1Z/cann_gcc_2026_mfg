import sys
sys.path.insert(0,'build'); sys.path.insert(0,'build/devlab/c2ub')
from _ship import ship
for l,r in [('build/devlab/c2ub/q8_k.cpp','/workspace/dsh/builds/c2ub/files/q8_k.cpp'),
            ('build/devlab/c2ub/driver.cpp','/workspace/dsh/harness/c2ub/driver.cpp')]:
    ship(l,r)