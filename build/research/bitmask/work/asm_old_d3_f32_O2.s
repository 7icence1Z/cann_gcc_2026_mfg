	.file	"asm_old_d3_f32_O2.cpp"
	.text
	.p2align 4
	.globl	probe_old_d3_f32_O2
	.def	probe_old_d3_f32_O2;	.scl	2;	.type	32;	.endef
probe_old_d3_f32_O2:
.LFB1062:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	movq	%r9, %r11
	pxor	%xmm0, %xmm0
	pushq	%r14
	.cfi_def_cfa_offset 24
	.cfi_offset 14, -24
	movq	%r8, %r14
	pushq	%r13
	.cfi_def_cfa_offset 32
	.cfi_offset 13, -32
	movq	%rdx, %r13
	pushq	%r12
	.cfi_def_cfa_offset 40
	.cfi_offset 12, -40
	movq	%rcx, %r12
	pushq	%rbp
	.cfi_def_cfa_offset 48
	.cfi_offset 6, -48
	pushq	%rdi
	.cfi_def_cfa_offset 56
	.cfi_offset 5, -56
	pushq	%rsi
	.cfi_def_cfa_offset 64
	.cfi_offset 4, -64
	pushq	%rbx
	.cfi_def_cfa_offset 72
	.cfi_offset 3, -72
	subq	$88, %rsp
	.cfi_def_cfa_offset 160
	movq	208(%rsp), %r10
	movaps	%xmm6, 16(%rsp)
	movss	248(%rsp), %xmm1
	movq	200(%rsp), %rbx
	movaps	%xmm7, 32(%rsp)
	movq	216(%rsp), %r15
	imulq	%r10, %r11
	comiss	%xmm0, %xmm1
	movss	224(%rsp), %xmm3
	movss	232(%rsp), %xmm4
	movss	240(%rsp), %xmm5
	movaps	%xmm8, 48(%rsp)
	.cfi_offset 23, -144
	.cfi_offset 24, -128
	.cfi_offset 25, -112
	movss	256(%rsp), %xmm6
	movaps	%xmm9, 64(%rsp)
	.cfi_offset 26, -96
	jbe	.L59
.L5:
	testq	%r10, %r10
	jle	.L1
	movq	$0, 8(%rsp)
	testq	%r15, %r15
	movq	192(%rsp), %rcx
	movabsq	$9223372036854775806, %rsi
	sete	7(%rsp)
	xorl	%edx, %edx
.L7:
	leaq	3(%rcx), %rdi
	movq	%rcx, %r8
	cmpq	%rbx, %rdi
	jge	.L30
	movq	$-4, %r8
	leaq	(%rcx,%rcx,2), %rax
	movq	%r14, 176(%rsp)
	subq	%rcx, %r8
	movq	%rbx, 200(%rsp)
	leaq	(%r14,%rax,4), %rax
	addq	%rbx, %r8
	andq	$-4, %r8
	leaq	4(%rcx,%r8), %r8
	jmp	.L29
	.p2align 4,,10
	.p2align 3
.L64:
	cmpq	%rcx, %r9
	jne	.L10
	cmpb	$0, 7(%rsp)
	jne	.L10
	comiss	%xmm7, %xmm6
	jnb	.L11
	comiss	%xmm8, %xmm6
	jnb	.L12
.L62:
	comiss	%xmm9, %xmm6
	jb	.L14
.L13:
	cmpq	%rdi, %r9
	je	.L14
.L27:
	leaq	(%r11,%rdx), %rbx
	cmpq	%rbx, %rsi
	jb	.L28
	movq	%r9, (%r12,%rbx,8)
	movq	%rdi, 0(%r13,%rbx,8)
.L28:
	addq	$1, %rdx
	cmpq	%rdx, %r10
	je	.L1
.L14:
	addq	$4, %rcx
	addq	$48, %rax
	cmpq	%rcx, %r8
	je	.L60
	leaq	3(%rcx), %rdi
.L29:
	movss	12(%rax), %xmm2
	movss	(%rax), %xmm1
	leaq	1(%rcx), %rbx
	leaq	2(%rcx), %rbp
	movss	16(%rax), %xmm7
	movss	28(%rax), %xmm8
	subss	%xmm3, %xmm2
	movss	4(%rax), %xmm0
	subss	%xmm3, %xmm1
	movss	40(%rax), %xmm9
	subss	%xmm4, %xmm7
	subss	%xmm4, %xmm8
	subss	%xmm4, %xmm0
	subss	%xmm4, %xmm9
	mulss	%xmm2, %xmm2
	mulss	%xmm7, %xmm7
	mulss	%xmm8, %xmm8
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm9, %xmm9
	addss	%xmm7, %xmm2
	movss	20(%rax), %xmm7
	subss	%xmm5, %xmm7
	addss	%xmm0, %xmm1
	movss	8(%rax), %xmm0
	mulss	%xmm7, %xmm7
	subss	%xmm5, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm2, %xmm7
	movss	24(%rax), %xmm2
	subss	%xmm3, %xmm2
	addss	%xmm1, %xmm0
	mulss	%xmm2, %xmm2
	comiss	%xmm0, %xmm6
	addss	%xmm8, %xmm2
	movss	32(%rax), %xmm8
	subss	%xmm5, %xmm8
	mulss	%xmm8, %xmm8
	addss	%xmm2, %xmm8
	movss	36(%rax), %xmm2
	subss	%xmm3, %xmm2
	mulss	%xmm2, %xmm2
	addss	%xmm9, %xmm2
	movss	44(%rax), %xmm9
	subss	%xmm5, %xmm9
	mulss	%xmm9, %xmm9
	addss	%xmm2, %xmm9
	jnb	.L64
.L8:
	comiss	%xmm7, %xmm6
	jb	.L19
	cmpq	%rbx, %r9
	jne	.L11
	cmpb	$0, 7(%rsp)
	je	.L65
.L11:
	leaq	(%r11,%rdx), %r14
	cmpq	%r14, %rsi
	jb	.L22
	movq	%r9, (%r12,%r14,8)
	movq	%rbx, 0(%r13,%r14,8)
.L22:
	addq	$1, %rdx
	cmpq	%rdx, %r10
	je	.L1
.L19:
	comiss	%xmm8, %xmm6
	jb	.L23
	testq	%r15, %r15
	jne	.L21
.L12:
	leaq	(%r11,%rdx), %rbx
	cmpq	%rbx, %rsi
	jb	.L25
	movq	%r9, (%r12,%rbx,8)
	movq	%rbp, 0(%r13,%rbx,8)
.L25:
	addq	$1, %rdx
	cmpq	%rdx, %r10
	je	.L1
.L23:
	comiss	%xmm9, %xmm6
	jb	.L14
	testq	%r15, %r15
	je	.L27
	jmp	.L13
	.p2align 4,,10
	.p2align 3
.L10:
	leaq	(%r11,%rdx), %r14
	cmpq	%r14, %rsi
	jb	.L15
	movq	%r9, (%r12,%r14,8)
	movq	%rcx, 0(%r13,%r14,8)
.L15:
	addq	$1, %rdx
	cmpq	%rdx, %r10
	jne	.L8
.L1:
	movaps	16(%rsp), %xmm6
	movaps	32(%rsp), %xmm7
	movaps	48(%rsp), %xmm8
	movaps	64(%rsp), %xmm9
	addq	$88, %rsp
	.cfi_remember_state
	.cfi_restore 26
	.cfi_restore 25
	.cfi_restore 24
	.cfi_restore 23
	.cfi_def_cfa_offset 72
	popq	%rbx
	.cfi_restore 3
	.cfi_def_cfa_offset 64
	popq	%rsi
	.cfi_restore 4
	.cfi_def_cfa_offset 56
	popq	%rdi
	.cfi_restore 5
	.cfi_def_cfa_offset 48
	popq	%rbp
	.cfi_restore 6
	.cfi_def_cfa_offset 40
	popq	%r12
	.cfi_restore 12
	.cfi_def_cfa_offset 32
	popq	%r13
	.cfi_restore 13
	.cfi_def_cfa_offset 24
	popq	%r14
	.cfi_restore 14
	.cfi_def_cfa_offset 16
	popq	%r15
	.cfi_restore 15
	.cfi_def_cfa_offset 8
	ret
	.p2align 4,,10
	.p2align 3
.L65:
	.cfi_restore_state
	comiss	%xmm8, %xmm6
	jb	.L62
	.p2align 4
	.p2align 3
.L21:
	cmpq	%rbp, %r9
	jne	.L12
	jmp	.L62
	.p2align 4,,10
	.p2align 3
.L60:
	movq	176(%rsp), %r14
	movq	200(%rsp), %rbx
.L30:
	cmpq	%r8, %rbx
	jle	.L32
	leaq	(%r8,%r8,2), %rax
	movzbl	7(%rsp), %ebp
	movabsq	$9223372036854775806, %rdi
	leaq	(%r14,%rax,4), %rax
	jmp	.L37
	.p2align 6
	.p2align 4,,10
	.p2align 3
.L33:
	addq	$1, %r8
	addq	$12, %rax
	cmpq	%r8, %rbx
	je	.L32
.L37:
	movss	(%rax), %xmm0
	movss	4(%rax), %xmm1
	subss	%xmm3, %xmm0
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rax), %xmm0
	subss	%xmm5, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm6
	jb	.L33
	cmpq	%r8, %r9
	jne	.L46
	testb	%bpl, %bpl
	je	.L33
.L46:
	leaq	(%r11,%rdx), %rcx
	cmpq	%rcx, %rdi
	jb	.L36
	movq	%r9, (%r12,%rcx,8)
	movq	%r8, 0(%r13,%rcx,8)
.L36:
	addq	$1, %rdx
	cmpq	%rdx, %r10
	je	.L1
	addq	$1, %r8
	addq	$12, %rax
	cmpq	%r8, %rbx
	jne	.L37
.L32:
	movzbl	8(%rsp), %r8d
	movq	$1, 8(%rsp)
	xorl	$1, %r8d
	cmpq	%rdx, %r10
	setg	%al
	xorl	%ecx, %ecx
	testb	%al, %r8b
	je	.L6
	movq	192(%rsp), %rbx
	jmp	.L7
	.p2align 4,,10
	.p2align 3
.L59:
	xorl	%edx, %edx
	comiss	%xmm0, %xmm6
	ja	.L5
.L6:
	cmpq	%rdx, %r10
	jle	.L1
	movabsq	$9223372036854775806, %rax
	addq	%r11, %rdx
	addq	%r11, %r10
	.p2align 5
	.p2align 4
	.p2align 3
.L39:
	cmpq	%rdx, %rax
	jb	.L38
	movq	$-1, (%r12,%rdx,8)
	movq	$-1, 0(%r13,%rdx,8)
.L38:
	addq	$1, %rdx
	cmpq	%rdx, %r10
	jne	.L39
	jmp	.L1
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
