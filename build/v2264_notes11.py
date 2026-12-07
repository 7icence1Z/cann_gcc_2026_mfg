# -*- coding: utf-8 -*-
import io

P = r'ops\radius\v2264-c3-stream\NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()

add = '''
## 11. 平台 HTTP 400 ⇒ 交付包内禁用串清零

首交被平台以 `提交代码中存在不合规内容` 拒回（未扣额度）。根因 = 包里残留两处本机仪器：
头部 `#if defined(RADIUS_C3_STREAM_STATS)` + `#include <stdio.h>`、尾部 `#ifdef ... fprintf(stderr, ...) #endif`。
即便宏永不定义，**静态字符串扫描仍会命中 `fprintf` / `stdio` / `stderr`**。

**改**：两块连同注释整段删除；统计输出改为在 `build/v2264_stream.py` 里文本注入（B 列定义宏才打印）。
交付包四文件对 `printf/fprintf/stdio/stderr/cerr/getenv/puts(` **大小写不敏感计数全 0**
（`cout` 的 3 处命中是基线既有标识符 `vecOut0`，不是输出函数，未动基线）。

体积降至 **389 342 B**（`其中 op_host / tiling 三个文件与血统逐字节相同`）。
'''
t = t.rstrip('\n') + '\n' + add
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
b = open(P, 'rb').read()
print('NOTES %d B CRLF %d' % (len(b), b.count(b'\r\n')))
