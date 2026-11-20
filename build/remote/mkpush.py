"""把一个本地文件包成 heredoc 粘贴件：cat > <远端路径> <<'RADEOF' ... RADEOF

用 write 工具生成的 .py，避免 PowerShell 引号/反引号毁文件。
用: python mkpush.py <本地文件> <远端路径> <输出txt>
"""
import io
import sys

src, dst, out = sys.argv[1], sys.argv[2], sys.argv[3]
with io.open(src, 'r', encoding='utf-8', newline='') as f:
    body = f.read().replace('\r\n', '\n')
if not body.endswith('\n'):
    body += '\n'
assert 'RADEOF' not in body, 'body collides with delimiter'
text = "cat > %s <<'RADEOF'\n%sRADEOF\n" % (dst, body)
with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)
print('push %s -> %s : %d B body, %d B paste' % (src, dst, len(body.encode('utf-8')), len(text.encode('utf-8'))))
