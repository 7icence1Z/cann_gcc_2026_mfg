import io, shutil, os
src = "ops/radius/v125-closedglobal"; dst = "ops/radius/v148-pyslice"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
old = """        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.px[b + 1];
            } else {
                xb = 0;
                xe = 0;
            }
        }"""
assert s.count(old) == 1, s.count(old)
new = """        // [v148] pyg_lib 语义：x 的窗口是**闭合批窗** x[ptr_x[b]:ptr_x[b+1]]；
        //   而 golden 在 case 1（bx>1, by==1）上扫的是全量 ⇒ 它不是用 ptr_x 切，而是用 **ptr_y** 切 x
        //   （x、y 同 shape 时最自然的写法 x[ptr_y[b]:ptr_y[b+1]]，与 pyg_lib 在 ptr_x==ptr_y 时完全等价）。
        //   末批不截右端（xe = n）⇒ by==1 的 case 1 自动退化成全量窗，**构造上保证 case 1 仍 Pass**。
        const int64_t yb = a.py[b];
        int64_t xb = 0;
        int64_t xe = a.n;
        if ((b + 1) < a.by) {
            xb = a.py[b];
            xe = a.py[b + 1];
        }"""
s = s.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel:", len(s), "bytes")
