import io, sys
sys.stdout.reconfigure(encoding="utf-8")
p = r"build/cb01/c6gate/cov.py"
s = io.open(p, encoding="utf-8", newline="").read()
s = s.replace("""    log('   %-10s %-11s %-5s %8s %8s %8s %8s %8s %8s %8s %8s %8s %8s'
        % ('fixture', 'density', 'var', 'qscan', '命中', '分段路', 'm4槽', '头段', '尾段',
           'nhx支', '老路', 'ign支', 'GatherMask'))""",
"""    log('   %-10s %-11s %-5s %8s %8s %8s %8s %8s %8s %8s %8s %8s %8s %8s'
        % ('fixture', 'density', 'var', 'qscan', '逐命中', '掩码字', 'm4槽', 'GatherMask',
           '头段', '尾段', 'nhx支', '老路', 'ign支', '空槽填'))""")
s = s.replace("""                log('   %-10s %-11s %-5s %8d %8d %8d %8d %8d %8d %8d %8d %8d %8d'
                    % (lbl, kk, w, t['qscan'], st['hits'], t['seg'], t['m4slots'], t['head'],
                       t['tail'], t['nhx'], t['oldpair'] + t['olds'], t['ignp'] + t['igns'],
                       t['seggm'] + t['qgm']))""",
"""                log('   %-10s %-11s %-5s %8d %8d %8d %8d %8d %8d %8d %8d %8d %8d %8d'
                    % (lbl, kk, w, t['qscan'], st['hits'], t['segw'], t['m4slots'],
                       t['seggm'] + t['qgm'], t['head'], t['tail'], t['nhx'],
                       t['oldpair'] + t['olds'], t['ignp'] + t['igns'], t['fill']))""")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
