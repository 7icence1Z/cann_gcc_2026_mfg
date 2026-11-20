#!/bin/bash
set +e
A=/workspace/dsh/variants/dt0a/install
B=/workspace/dsh/variants/bdim20/install
echo "=== 安装树差异（A=dt0a/v373, B=bdim20）==="
( cd $A && find . -type f | sort | xargs md5sum ) > /tmp/A.md5 2>/dev/null
( cd $B && find . -type f | sort | xargs md5sum ) > /tmp/B.md5 2>/dev/null
echo "A files=$(wc -l < /tmp/A.md5)  B files=$(wc -l < /tmp/B.md5)"
diff /tmp/A.md5 /tmp/B.md5 | head -20
echo "=== 若有差异，上面就是；空 = 两棵树完全一样（则本实验是空跑）==="
echo "=== 顺手确认 block_dim 真的写进了某个二进制 ==="
grep -c 'block_dim' $B/vendors/customize/op_api/include/*.h 2>/dev/null | head -3
for f in $(find $B -type f -name '*.so' | head -8); do echo "  $f $(stat -c%s $f) B $(md5sum $f | cut -c1-8)"; done
