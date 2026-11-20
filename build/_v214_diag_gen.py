# -*- coding: utf-8 -*-
"""v214 诊断：用 test_v210_statement.py 的 STUB 单独编宿主，看空 InferShape 之后
InferShape 返回什么、out.dims 是多大、TilingFunc 还能不能过。"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('runner', ROOT / 'refs/radius-research/test_v210_statement.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

pkg = ROOT / sys.argv[1] if len(sys.argv) > 1 else ROOT / 'ops/radius/v214-statement-derisk'
host = (pkg / 'op_host/radius.cpp').read_text(encoding='utf-8')
host = '\n'.join(l for l in host.splitlines() if not l.startswith(('#include', '#pragma once')))
host = host.split('\nnamespace ops {', 1)[0]
tiling = (pkg / 'op_kernel/radius_tiling.h').read_text(encoding='utf-8')
tiling = '\n'.join(l for l in tiling.splitlines() if not l.startswith(('#include', '#pragma once')))

MAIN = r'''
int main(){
    gert::RuntimeAttrs attrs{1.0f, 32, false, false};
    gert::InferShapeContext ctx{{{3, 2}}, {}, &attrs};
    auto s1 = ge::InferShape(&ctx);
    std::printf("InferShape status=%d dimnum=%zu", (int)s1, ctx.out.dims.size());
    for (auto v : ctx.out.dims) std::printf(" %lld", (long long)v);
    std::printf("\n");
    gert::InferDataTypeContext dt;
    auto s2 = ge::InferDataType(&dt);
    std::printf("InferDataType status=%d dtype=%d\n", (int)s2, (int)dt.dtype);
    RadiusTilingData td{};
    gert::TilingContext tiling{{{{{6, 2}}}, {{{3, 2}}}, {{{2}}}, {{{2}}}}, {ctx.out},
                               {{ge::DT_FLOAT}, {ge::DT_FLOAT}}, &attrs, &td};
    auto s3 = optiling::TilingFunc(&tiling);
    std::printf("TilingFunc status=%d (0=SUCCESS 1=FAILED)\n", (int)s3);
    return 0;
}
'''

src = ROOT / 'build/_v214_host_diag.cpp'
exe = ROOT / 'build/_v214_host_diag.exe'
src.write_text(m.STUB + '\n' + tiling + '\n' + host + '\n' + MAIN, encoding='utf-8', newline='\n')
r = subprocess.run(['g++', '-std=c++17', '-O2', str(src), '-o', str(exe)])
print('compile_exit =', r.returncode)
if r.returncode == 0:
    subprocess.run([str(exe)])
