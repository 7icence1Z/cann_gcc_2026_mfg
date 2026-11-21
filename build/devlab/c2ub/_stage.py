import sys
sys.path.insert(0,'build'); sys.path.insert(0,'build/devlab/c2ub')
from _ship import ship
for l,r in [('build/devlab/c2ub/q8.json','/workspace/dsh/builds/c2ub/files/q8.json'),
            ('build/devlab/c2ub/q8_tiling.h','/workspace/dsh/builds/c2ub/files/q8_tiling.h'),
            ('build/devlab/c2ub/q8_k.cpp','/workspace/dsh/builds/c2ub/files/q8_k.cpp'),
            ('build/devlab/c2ub/q8.host.cpp','/workspace/dsh/builds/c2ub/files/q8.host.cpp'),
            ('build/devlab/c2ub/_gen.sh','/workspace/dsh/scripts/c2ub_gen.sh'),
            ('build/devlab/c2ub/_build.sh','/workspace/dsh/scripts/c2ub_build.sh'),
            ('build/devlab/c2ub/_run.sh','/workspace/dsh/scripts/c2ub_run.sh'),
            ('build/devlab/c2ub/driver.cpp','/workspace/dsh/harness/c2ub/driver.cpp')]:
    ship(l,r)