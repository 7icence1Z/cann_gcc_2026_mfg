	.file	"asm_old_d2_f16_O2.cpp"
	.text
	.p2align 4
	.globl	probe_old_d2_f16_O2
	.def	probe_old_d2_f16_O2;	.scl	2;	.type	32;	.endef
probe_old_d2_f16_O2:
.LFB1062:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	pxor	%xmm0, %xmm0
	pushq	%r14
	.cfi_def_cfa_offset 24
	.cfi_offset 14, -24
	pushq	%r13
	.cfi_def_cfa_offset 32
	.cfi_offset 13, -32
	movq	%r8, %r13
	pushq	%r12
	.cfi_def_cfa_offset 40
	.cfi_offset 12, -40
	pushq	%rbp
	.cfi_def_cfa_offset 48
	.cfi_offset 6, -48
	pushq	%rdi
	.cfi_def_cfa_offset 56
	.cfi_offset 5, -56
	pushq	%rsi
	.cfi_def_cfa_offset 64
	.cfi_offset 4, -64
	movq	%r9, %rsi
	pushq	%rbx
	.cfi_def_cfa_offset 72
	.cfi_offset 3, -72
	subq	$56, %rsp
	.cfi_def_cfa_offset 128
	movq	176(%rsp), %r11
	movaps	%xmm6, 16(%rsp)
	movss	216(%rsp), %xmm1
	movaps	%xmm7, 32(%rsp)
	.cfi_offset 23, -112
	.cfi_offset 24, -96
	movq	168(%rsp), %r14
	movss	192(%rsp), %xmm5
	imulq	%r11, %rsi
	comiss	%xmm0, %xmm1
	movq	%rcx, 128(%rsp)
	movss	200(%rsp), %xmm6
	movq	%rdx, 136(%rsp)
	movss	224(%rsp), %xmm7
	jbe	.L129
.L5:
	testq	%r11, %r11
	jle	.L1
	movq	$0, 8(%rsp)
	movq	160(%rsp), %r8
	movq	%r13, %rdi
	cmpq	$0, 184(%rsp)
	sete	7(%rsp)
	xorl	%ecx, %ecx
.L7:
	leaq	3(%r8), %rbp
	movq	%r8, %r10
	cmpq	%rbp, %r14
	jle	.L62
	movq	$-4, %rax
	movq	%rdi, 144(%rsp)
	leaq	(%rdi,%r8,4), %rdx
	subq	%r8, %rax
	movq	%r14, 168(%rsp)
	addq	%r14, %rax
	andq	$-4, %rax
	leaq	4(%r8,%rax), %r10
	.p2align 4
	.p2align 3
.L61:
	movzwl	(%rdx), %r13d
	movl	%r13d, %edi
	movl	%r13d, %r12d
	movl	%r13d, %eax
	sall	$16, %edi
	shrw	$10, %r12w
	andl	$1023, %eax
	andl	$-2147483648, %edi
	andw	$31, %r12w
	jne	.L8
	movd	%edi, %xmm0
	testw	$1023, %r13w
	je	.L10
	xorl	%r12d, %r12d
	.p2align 4
	.p2align 4
	.p2align 3
.L9:
	movl	%eax, %r13d
	addl	%eax, %eax
	addl	$1, %r12d
	testb	$4, %ah
	je	.L9
	movl	$113, %eax
	sall	$14, %r13d
	subl	%r12d, %eax
	andl	$8380416, %r13d
	sall	$23, %eax
	orl	%eax, %edi
	orl	%r13d, %edi
	movd	%edi, %xmm0
.L10:
	movzwl	2(%rdx), %r13d
	subss	%xmm5, %xmm0
	movl	%r13d, %edi
	movl	%r13d, %r12d
	movl	%r13d, %eax
	sall	$16, %edi
	shrw	$10, %r12w
	andl	$1023, %eax
	andl	$-2147483648, %edi
	andw	$31, %r12w
	jne	.L12
	movd	%edi, %xmm1
	testw	$1023, %r13w
	je	.L14
	xorl	%r12d, %r12d
	.p2align 4
	.p2align 4
	.p2align 3
.L13:
	movl	%eax, %r13d
	addl	%eax, %eax
	addl	$1, %r12d
	testb	$4, %ah
	je	.L13
	movl	$113, %eax
	sall	$14, %r13d
	subl	%r12d, %eax
	andl	$8380416, %r13d
	sall	$23, %eax
	orl	%eax, %edi
	orl	%r13d, %edi
	movd	%edi, %xmm1
.L14:
	subss	%xmm6, %xmm1
	mulss	%xmm0, %xmm0
	movzwl	4(%rdx), %r14d
	leaq	1(%r8), %rdi
	movl	%r14d, %r12d
	movl	%r14d, %r13d
	movl	%r14d, %eax
	mulss	%xmm1, %xmm1
	sall	$16, %r12d
	andl	$1023, %eax
	shrw	$10, %r13w
	andl	$-2147483648, %r12d
	addss	%xmm1, %xmm0
	andw	$31, %r13w
	jne	.L16
	movd	%r12d, %xmm1
	testw	$1023, %r14w
	je	.L18
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L17:
	movl	%eax, %r14d
	addl	%eax, %eax
	addl	$1, %r13d
	testb	$4, %ah
	je	.L17
	movl	$113, %eax
	sall	$14, %r14d
	subl	%r13d, %eax
	andl	$8380416, %r14d
	sall	$23, %eax
	orl	%eax, %r12d
	orl	%r14d, %r12d
	movd	%r12d, %xmm1
.L18:
	movzwl	6(%rdx), %r14d
	subss	%xmm5, %xmm1
	movl	%r14d, %r12d
	movl	%r14d, %r13d
	movl	%r14d, %eax
	sall	$16, %r12d
	shrw	$10, %r13w
	andl	$1023, %eax
	andl	$-2147483648, %r12d
	andw	$31, %r13w
	jne	.L20
	movd	%r12d, %xmm2
	testw	$1023, %r14w
	je	.L22
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L21:
	movl	%eax, %r14d
	addl	%eax, %eax
	addl	$1, %r13d
	testb	$4, %ah
	je	.L21
	movl	$113, %eax
	sall	$14, %r14d
	subl	%r13d, %eax
	andl	$8380416, %r14d
	sall	$23, %eax
	orl	%eax, %r12d
	orl	%r14d, %r12d
	movd	%r12d, %xmm2
.L22:
	subss	%xmm6, %xmm2
	mulss	%xmm1, %xmm1
	movzwl	8(%rdx), %r15d
	leaq	2(%r8), %r12
	movl	%r15d, %r13d
	movl	%r15d, %r14d
	movl	%r15d, %eax
	mulss	%xmm2, %xmm2
	sall	$16, %r13d
	andl	$1023, %eax
	shrw	$10, %r14w
	andl	$-2147483648, %r13d
	addss	%xmm2, %xmm1
	andw	$31, %r14w
	jne	.L24
	movd	%r13d, %xmm2
	testw	$1023, %r15w
	je	.L26
	xorl	%r14d, %r14d
	.p2align 4
	.p2align 4
	.p2align 3
.L25:
	movl	%eax, %r15d
	addl	%eax, %eax
	addl	$1, %r14d
	testb	$4, %ah
	je	.L25
	movl	$113, %eax
	sall	$14, %r15d
	subl	%r14d, %eax
	andl	$8380416, %r15d
	sall	$23, %eax
	orl	%eax, %r13d
	orl	%r15d, %r13d
	movd	%r13d, %xmm2
.L26:
	movzwl	10(%rdx), %r15d
	subss	%xmm5, %xmm2
	movl	%r15d, %r13d
	movl	%r15d, %r14d
	movl	%r15d, %eax
	sall	$16, %r13d
	shrw	$10, %r14w
	andl	$1023, %eax
	andl	$-2147483648, %r13d
	andw	$31, %r14w
	jne	.L28
	movd	%r13d, %xmm3
	testw	$1023, %r15w
	je	.L30
	xorl	%r14d, %r14d
	.p2align 4
	.p2align 4
	.p2align 3
.L29:
	movl	%eax, %r15d
	addl	%eax, %eax
	addl	$1, %r14d
	testb	$4, %ah
	je	.L29
	movl	$113, %eax
	sall	$14, %r15d
	subl	%r14d, %eax
	andl	$8380416, %r15d
	sall	$23, %eax
	orl	%eax, %r13d
	orl	%r15d, %r13d
	movd	%r13d, %xmm3
.L30:
	subss	%xmm6, %xmm3
	mulss	%xmm2, %xmm2
	movzwl	12(%rdx), %r15d
	movl	%r15d, %r13d
	movl	%r15d, %r14d
	movl	%r15d, %eax
	mulss	%xmm3, %xmm3
	sall	$16, %r13d
	andl	$1023, %eax
	shrw	$10, %r14w
	andl	$-2147483648, %r13d
	addss	%xmm3, %xmm2
	andw	$31, %r14w
	jne	.L32
	movd	%r13d, %xmm3
	testw	$1023, %r15w
	je	.L34
	xorl	%r14d, %r14d
	.p2align 4
	.p2align 4
	.p2align 3
.L33:
	movl	%eax, %r15d
	addl	%eax, %eax
	addl	$1, %r14d
	testb	$4, %ah
	je	.L33
	movl	$113, %eax
	sall	$14, %r15d
	subl	%r14d, %eax
	andl	$8380416, %r15d
	sall	$23, %eax
	orl	%eax, %r13d
	orl	%r15d, %r13d
	movd	%r13d, %xmm3
.L34:
	movzwl	14(%rdx), %r15d
	subss	%xmm5, %xmm3
	movl	%r15d, %r13d
	movl	%r15d, %r14d
	movl	%r15d, %eax
	sall	$16, %r13d
	shrw	$10, %r14w
	andl	$1023, %eax
	andl	$-2147483648, %r13d
	andw	$31, %r14w
	jne	.L36
	movd	%r13d, %xmm4
	testw	$1023, %r15w
	je	.L38
	xorl	%r14d, %r14d
	.p2align 4
	.p2align 4
	.p2align 3
.L37:
	movl	%eax, %r15d
	addl	%eax, %eax
	addl	$1, %r14d
	testb	$4, %ah
	je	.L37
	movl	$113, %eax
	sall	$14, %r15d
	subl	%r14d, %eax
	andl	$8380416, %r15d
	sall	$23, %eax
	orl	%eax, %r13d
	orl	%r15d, %r13d
	movd	%r13d, %xmm4
.L38:
	mulss	%xmm3, %xmm3
	comiss	%xmm0, %xmm7
	subss	%xmm6, %xmm4
	mulss	%xmm4, %xmm4
	addss	%xmm4, %xmm3
	jb	.L40
	cmpq	%r8, %r9
	jne	.L42
	cmpb	$0, 7(%rsp)
	jne	.L42
	comiss	%xmm1, %xmm7
	jnb	.L43
	comiss	%xmm2, %xmm7
	jnb	.L44
.L132:
	comiss	%xmm3, %xmm7
	jb	.L46
.L45:
	cmpq	%rbp, %r9
	je	.L46
.L59:
	movabsq	$9223372036854775806, %rdi
	leaq	(%rsi,%rcx), %rax
	cmpq	%rax, %rdi
	jb	.L60
	movq	128(%rsp), %rdi
	movq	%r9, (%rdi,%rax,8)
	movq	136(%rsp), %rdi
	movq	%rbp, (%rdi,%rax,8)
.L60:
	addq	$1, %rcx
	cmpq	%rcx, %r11
	je	.L1
.L46:
	addq	$4, %r8
	addq	$16, %rdx
	cmpq	%r10, %r8
	je	.L130
	leaq	3(%r8), %rbp
	jmp	.L61
	.p2align 4,,10
	.p2align 3
.L42:
	movabsq	$9223372036854775806, %r15
	leaq	(%rsi,%rcx), %rax
	cmpq	%rax, %r15
	jb	.L47
	movq	128(%rsp), %r15
	movq	%r9, (%r15,%rax,8)
	movq	136(%rsp), %r15
	movq	%r8, (%r15,%rax,8)
.L47:
	addq	$1, %rcx
	cmpq	%rcx, %r11
	je	.L1
.L40:
	comiss	%xmm1, %xmm7
	jb	.L51
	cmpq	%rdi, %r9
	jne	.L43
	cmpb	$0, 7(%rsp)
	je	.L134
.L43:
	movabsq	$9223372036854775806, %r15
	leaq	(%rsi,%rcx), %rax
	cmpq	%rax, %r15
	jb	.L54
	movq	128(%rsp), %r15
	movq	%r9, (%r15,%rax,8)
	movq	136(%rsp), %r15
	movq	%rdi, (%r15,%rax,8)
.L54:
	addq	$1, %rcx
	cmpq	%rcx, %r11
	je	.L1
.L51:
	comiss	%xmm2, %xmm7
	jb	.L55
	cmpq	$0, 184(%rsp)
	jne	.L53
.L44:
	movabsq	$9223372036854775806, %rdi
	leaq	(%rsi,%rcx), %rax
	cmpq	%rax, %rdi
	jb	.L57
	movq	128(%rsp), %rdi
	movq	%r9, (%rdi,%rax,8)
	movq	136(%rsp), %rdi
	movq	%r12, (%rdi,%rax,8)
.L57:
	addq	$1, %rcx
	cmpq	%rcx, %r11
	je	.L1
.L55:
	comiss	%xmm3, %xmm7
	jb	.L46
	cmpq	$0, 184(%rsp)
	je	.L59
	jmp	.L45
	.p2align 4,,10
	.p2align 3
.L36:
	sall	$13, %eax
	orl	%eax, %r13d
	leal	112(%r14), %eax
	sall	$23, %eax
	orl	%r13d, %eax
	orl	$2139095040, %r13d
	cmpw	$31, %r14w
	cmove	%r13d, %eax
	movd	%eax, %xmm4
	jmp	.L38
	.p2align 4,,10
	.p2align 3
.L32:
	sall	$13, %eax
	orl	%eax, %r13d
	leal	112(%r14), %eax
	sall	$23, %eax
	orl	%r13d, %eax
	orl	$2139095040, %r13d
	cmpw	$31, %r14w
	cmove	%r13d, %eax
	movd	%eax, %xmm3
	jmp	.L34
	.p2align 4,,10
	.p2align 3
.L28:
	sall	$13, %eax
	orl	%eax, %r13d
	leal	112(%r14), %eax
	sall	$23, %eax
	orl	%r13d, %eax
	orl	$2139095040, %r13d
	cmpw	$31, %r14w
	cmove	%r13d, %eax
	movd	%eax, %xmm3
	jmp	.L30
	.p2align 4,,10
	.p2align 3
.L24:
	sall	$13, %eax
	orl	%eax, %r13d
	leal	112(%r14), %eax
	sall	$23, %eax
	orl	%r13d, %eax
	orl	$2139095040, %r13d
	cmpw	$31, %r14w
	cmove	%r13d, %eax
	movd	%eax, %xmm2
	jmp	.L26
	.p2align 4,,10
	.p2align 3
.L20:
	sall	$13, %eax
	orl	%eax, %r12d
	leal	112(%r13), %eax
	sall	$23, %eax
	orl	%r12d, %eax
	orl	$2139095040, %r12d
	cmpw	$31, %r13w
	cmove	%r12d, %eax
	movd	%eax, %xmm2
	jmp	.L22
	.p2align 4,,10
	.p2align 3
.L16:
	sall	$13, %eax
	orl	%eax, %r12d
	leal	112(%r13), %eax
	sall	$23, %eax
	orl	%r12d, %eax
	orl	$2139095040, %r12d
	cmpw	$31, %r13w
	cmove	%r12d, %eax
	movd	%eax, %xmm1
	jmp	.L18
	.p2align 4,,10
	.p2align 3
.L12:
	sall	$13, %eax
	orl	%eax, %edi
	leal	112(%r12), %eax
	sall	$23, %eax
	orl	%edi, %eax
	orl	$2139095040, %edi
	cmpw	$31, %r12w
	cmove	%edi, %eax
	movd	%eax, %xmm1
	jmp	.L14
	.p2align 4,,10
	.p2align 3
.L8:
	sall	$13, %eax
	orl	%eax, %edi
	leal	112(%r12), %eax
	sall	$23, %eax
	orl	%edi, %eax
	orl	$2139095040, %edi
	cmpw	$31, %r12w
	cmove	%edi, %eax
	movd	%eax, %xmm0
	jmp	.L10
.L129:
	xorl	%ecx, %ecx
	comiss	%xmm0, %xmm7
	ja	.L5
.L6:
	cmpq	%rcx, %r11
	jle	.L1
	movq	128(%rsp), %rdx
	movq	136(%rsp), %r8
	addq	%rsi, %rcx
	addq	%rsi, %r11
	movabsq	$9223372036854775806, %rax
	.p2align 5
	.p2align 4
	.p2align 3
.L79:
	cmpq	%rcx, %rax
	jb	.L78
	movq	$-1, (%rdx,%rcx,8)
	movq	$-1, (%r8,%rcx,8)
.L78:
	addq	$1, %rcx
	cmpq	%rcx, %r11
	jne	.L79
.L1:
	movaps	16(%rsp), %xmm6
	movaps	32(%rsp), %xmm7
	addq	$56, %rsp
	.cfi_remember_state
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
.L134:
	.cfi_restore_state
	comiss	%xmm2, %xmm7
	jb	.L132
	.p2align 4
	.p2align 3
.L53:
	cmpq	%r12, %r9
	jne	.L44
	jmp	.L132
	.p2align 4,,10
	.p2align 3
.L130:
	movq	144(%rsp), %rdi
	movq	168(%rsp), %r14
.L62:
	cmpq	%r10, %r14
	jle	.L64
	movzbl	7(%rsp), %r15d
	movl	$113, %r8d
	movabsq	$9223372036854775806, %r13
	.p2align 4
	.p2align 3
.L77:
	movzwl	(%rdi,%r10,4), %r12d
	movl	%r12d, %edx
	movl	%r12d, %ebp
	movl	%r12d, %eax
	sall	$16, %edx
	shrw	$10, %bp
	andl	$1023, %eax
	andl	$-2147483648, %edx
	andw	$31, %bp
	jne	.L65
	movd	%edx, %xmm0
	testw	$1023, %r12w
	je	.L67
	xorl	%ebp, %ebp
	.p2align 4
	.p2align 4
	.p2align 3
.L66:
	movl	%eax, %r12d
	addl	%eax, %eax
	addl	$1, %ebp
	testb	$4, %ah
	je	.L66
	movl	%r8d, %eax
	sall	$14, %r12d
	subl	%ebp, %eax
	andl	$8380416, %r12d
	sall	$23, %eax
	orl	%eax, %edx
	orl	%r12d, %edx
	movd	%edx, %xmm0
.L67:
	movzwl	2(%rdi,%r10,4), %r12d
	subss	%xmm5, %xmm0
	movl	%r12d, %edx
	movl	%r12d, %ebp
	movl	%r12d, %eax
	sall	$16, %edx
	shrw	$10, %bp
	andl	$1023, %eax
	andl	$-2147483648, %edx
	andw	$31, %bp
	jne	.L69
	movd	%edx, %xmm1
	testw	$1023, %r12w
	je	.L71
	xorl	%ebp, %ebp
	.p2align 4
	.p2align 4
	.p2align 3
.L70:
	movl	%eax, %r12d
	addl	%eax, %eax
	addl	$1, %ebp
	testb	$4, %ah
	je	.L70
	movl	%r8d, %eax
	sall	$14, %r12d
	subl	%ebp, %eax
	andl	$8380416, %r12d
	sall	$23, %eax
	orl	%eax, %edx
	orl	%r12d, %edx
	movd	%edx, %xmm1
.L71:
	subss	%xmm6, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm7
	jb	.L73
	cmpq	%r10, %r9
	jne	.L96
	testb	%r15b, %r15b
	jne	.L96
.L73:
	addq	$1, %r10
	cmpq	%r10, %r14
	jne	.L77
.L64:
	movzbl	8(%rsp), %edx
	movq	$1, 8(%rsp)
	xorl	$1, %edx
	cmpq	%rcx, %r11
	setg	%al
	xorl	%r8d, %r8d
	testb	%al, %dl
	je	.L6
	movq	160(%rsp), %r14
	jmp	.L7
	.p2align 4,,10
	.p2align 3
.L69:
	sall	$13, %eax
	orl	%eax, %edx
	leal	112(%rbp), %eax
	sall	$23, %eax
	orl	%edx, %eax
	orl	$2139095040, %edx
	cmpw	$31, %bp
	cmove	%edx, %eax
	movd	%eax, %xmm1
	jmp	.L71
	.p2align 4,,10
	.p2align 3
.L65:
	sall	$13, %eax
	orl	%eax, %edx
	leal	112(%rbp), %eax
	sall	$23, %eax
	orl	%edx, %eax
	orl	$2139095040, %edx
	cmpw	$31, %bp
	cmove	%edx, %eax
	movd	%eax, %xmm0
	jmp	.L67
	.p2align 4,,10
	.p2align 3
.L96:
	leaq	(%rsi,%rcx), %rax
	cmpq	%rax, %r13
	jb	.L76
	movq	128(%rsp), %rdx
	movq	%r9, (%rdx,%rax,8)
	movq	136(%rsp), %rdx
	movq	%r10, (%rdx,%rax,8)
.L76:
	addq	$1, %rcx
	cmpq	%rcx, %r11
	jne	.L73
	jmp	.L1
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
