import re,io
a=io.open('build/v1932_sort32/shim_sort32.h',encoding='utf-8',newline='').read()
b=io.open('build/research/2dtile/shim2dt.h',encoding='utf-8',newline='').read()
print('sort32 len',len(a),'lines',a.count('\n')+1)
print('shim2dt len',len(b),'lines',b.count('\n')+1)
i=a.index('// [v1932] 排序族桩'); j=a.index('Cast \u4e09\u65cf\u8865\u5145')
print('marker at',i,'cast at',j,'block bytes',j-i)
blk=a[i:j]
for nm in ['ShimUbOff','g_viol','ShimViol','ReinterpretCast','struct LocalTensor','g_n_','Sort32','MrgSortSrcList','MrgSort4Info','MrgSort(']:
    print('%-18s blk=%d shim2dt=%d' % (nm, blk.count(nm), b.count(nm)))
print('head of block:'); print(blk[:200])
print('tail of block:'); print(blk[-400:])
