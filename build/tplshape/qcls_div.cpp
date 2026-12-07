// 同源 C++ 证据：`/bn` 在 bn 是**运行时**值时编译出除法指令，在 bn 是**编译期常量**时
// 被强度削减成「乘法 + 移位」。这不是 AICore 周期数（x86-64 的 div 与 ARM 的 sdiv 价不同），
// 只证明一件事：**冻结后除法指令真的消失**（本仓唯一能做的编译器级证据，本机无 CANN/NPU）。
// 编译：g++ -O2 -S -masm=intel -fno-asynchronous-unwind-tables qcls_div.cpp -o qcls_div.s
extern "C" {

// 现状（v2516 L6100）：bn 来自 GetBlockNum()，运行时常量
int seg_runtime(int bid, int m, int bn) {
    return (int)((m * bid) / bn);
}

// 冻结后（QCLS=1）：m=75, bn=19 都是编译期常量
int seg_const_75_19(int bid) {
    return (75 * bid) / 19;
}

// 冻结后（QCLS=2）：m=77, bn=20
int seg_const_77_20(int bid) {
    return (77 * bid) / 20;
}

// nq 的两个端点：nq = q1 - q0，两条 const 除再相减
int seg_nq_const(int bid) {
    return (int)((75 * (bid + 1)) / 19 - (75 * bid) / 19);
}

}  // extern "C"
