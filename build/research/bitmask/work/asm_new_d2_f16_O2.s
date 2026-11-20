	.file	"asm_new_d2_f16_O2.cpp"
	.text
	.p2align 4
	.globl	probe_new_d2_f16_O2
	.def	probe_new_d2_f16_O2;	.scl	2;	.type	32;	.endef
probe_new_d2_f16_O2:
.LFB1062:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	movq	%r9, %r10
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
	movq	%r9, %r12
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
	subq	$120, %rsp
	.cfi_def_cfa_offset 192
	movq	240(%rsp), %r8
	movaps	%xmm6, 16(%rsp)
	movss	280(%rsp), %xmm1
	movss	256(%rsp), %xmm5
	movaps	%xmm7, 32(%rsp)
	.cfi_offset 23, -176
	.cfi_offset 24, -160
	movss	264(%rsp), %xmm6
	imulq	%r8, %r10
	comiss	%xmm0, %xmm1
	movq	%rcx, 192(%rsp)
	movss	288(%rsp), %xmm4
	movq	%rdx, 200(%rsp)
	movaps	%xmm8, 48(%rsp)
	movaps	%xmm9, 64(%rsp)
	movaps	%xmm10, 80(%rsp)
	movaps	%xmm11, 96(%rsp)
	.cfi_offset 25, -144
	.cfi_offset 26, -128
	.cfi_offset 27, -112
	.cfi_offset 28, -96
	jbe	.L263
.L2:
	testq	%r8, %r8
	jle	.L1
	xorl	%ebp, %ebp
	movq	224(%rsp), %rbx
	xorl	%eax, %eax
	movq	%r13, %r15
	movabsq	$9223372036854775806, %rsi
	movq	%rbp, 8(%rsp)
.L145:
	leaq	7(%rbx), %rdx
	cmpq	%rdx, 232(%rsp)
	jle	.L264
	movq	$-8, %rdx
	movq	%r15, (%rsp)
	leaq	(%r15,%rbx,4), %r11
	movq	192(%rsp), %rdi
	subq	%rbx, %rdx
	addq	232(%rsp), %rdx
	movq	200(%rsp), %rbp
	andq	$-8, %rdx
	movq	248(%rsp), %r15
	leaq	8(%rbx,%rdx), %r9
.L76:
	movzwl	(%r11), %r14d
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L4
	movd	%ecx, %xmm9
	testw	$1023, %r14w
	je	.L6
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L5:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L5
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm9
.L6:
	movzwl	2(%r11), %r14d
	subss	%xmm5, %xmm9
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L8
	movd	%ecx, %xmm0
	testw	$1023, %r14w
	je	.L10
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L9:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L9
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm0
.L10:
	subss	%xmm6, %xmm0
	mulss	%xmm9, %xmm9
	movzwl	4(%r11), %r14d
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	mulss	%xmm0, %xmm0
	sall	$16, %ecx
	andl	$1023, %edx
	shrw	$10, %r13w
	andl	$-2147483648, %ecx
	addss	%xmm0, %xmm9
	andw	$31, %r13w
	jne	.L12
	movd	%ecx, %xmm10
	testw	$1023, %r14w
	je	.L14
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L13:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L13
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm10
.L14:
	movzwl	6(%r11), %r14d
	subss	%xmm5, %xmm10
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L16
	movd	%ecx, %xmm0
	testw	$1023, %r14w
	je	.L18
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L17:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L17
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm0
.L18:
	subss	%xmm6, %xmm0
	mulss	%xmm10, %xmm10
	movzwl	8(%r11), %r14d
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	mulss	%xmm0, %xmm0
	sall	$16, %ecx
	andl	$1023, %edx
	shrw	$10, %r13w
	andl	$-2147483648, %ecx
	addss	%xmm0, %xmm10
	andw	$31, %r13w
	jne	.L20
	movd	%ecx, %xmm8
	testw	$1023, %r14w
	je	.L22
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L21:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L21
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm8
.L22:
	movzwl	10(%r11), %r14d
	subss	%xmm5, %xmm8
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L24
	movd	%ecx, %xmm0
	testw	$1023, %r14w
	je	.L26
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L25:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L25
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm0
.L26:
	subss	%xmm6, %xmm0
	mulss	%xmm8, %xmm8
	movzwl	12(%r11), %r14d
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	mulss	%xmm0, %xmm0
	sall	$16, %ecx
	andl	$1023, %edx
	shrw	$10, %r13w
	andl	$-2147483648, %ecx
	addss	%xmm0, %xmm8
	andw	$31, %r13w
	jne	.L28
	movd	%ecx, %xmm7
	testw	$1023, %r14w
	je	.L30
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L29:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L29
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm7
.L30:
	movzwl	14(%r11), %r14d
	subss	%xmm5, %xmm7
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L32
	movd	%ecx, %xmm0
	testw	$1023, %r14w
	je	.L34
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L33:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L33
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm0
.L34:
	subss	%xmm6, %xmm0
	mulss	%xmm7, %xmm7
	movzwl	16(%r11), %r14d
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	mulss	%xmm0, %xmm0
	sall	$16, %ecx
	andl	$1023, %edx
	shrw	$10, %r13w
	andl	$-2147483648, %ecx
	addss	%xmm0, %xmm7
	andw	$31, %r13w
	jne	.L36
	movd	%ecx, %xmm3
	testw	$1023, %r14w
	je	.L38
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L37:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L37
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm3
.L38:
	movzwl	18(%r11), %r14d
	subss	%xmm5, %xmm3
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L40
	movd	%ecx, %xmm0
	testw	$1023, %r14w
	je	.L42
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L41:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L41
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm0
.L42:
	subss	%xmm6, %xmm0
	mulss	%xmm3, %xmm3
	movzwl	20(%r11), %r14d
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	mulss	%xmm0, %xmm0
	sall	$16, %ecx
	andl	$1023, %edx
	shrw	$10, %r13w
	andl	$-2147483648, %ecx
	addss	%xmm0, %xmm3
	andw	$31, %r13w
	jne	.L44
	movd	%ecx, %xmm2
	testw	$1023, %r14w
	je	.L46
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L45:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L45
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm2
.L46:
	movzwl	22(%r11), %r14d
	subss	%xmm5, %xmm2
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L48
	movd	%ecx, %xmm0
	testw	$1023, %r14w
	je	.L50
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L49:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L49
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm0
.L50:
	subss	%xmm6, %xmm0
	mulss	%xmm2, %xmm2
	movzwl	24(%r11), %r14d
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	mulss	%xmm0, %xmm0
	sall	$16, %ecx
	andl	$1023, %edx
	shrw	$10, %r13w
	andl	$-2147483648, %ecx
	addss	%xmm0, %xmm2
	andw	$31, %r13w
	jne	.L52
	movd	%ecx, %xmm0
	testw	$1023, %r14w
	je	.L54
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L53:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L53
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm0
.L54:
	movzwl	26(%r11), %r14d
	subss	%xmm5, %xmm0
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L56
	movd	%ecx, %xmm1
	testw	$1023, %r14w
	je	.L58
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L57:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L57
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm1
.L58:
	subss	%xmm6, %xmm1
	mulss	%xmm0, %xmm0
	movzwl	28(%r11), %r14d
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	mulss	%xmm1, %xmm1
	sall	$16, %ecx
	andl	$1023, %edx
	shrw	$10, %r13w
	andl	$-2147483648, %ecx
	addss	%xmm0, %xmm1
	andw	$31, %r13w
	jne	.L60
	movd	%ecx, %xmm0
	testw	$1023, %r14w
	je	.L62
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L61:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L61
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm0
.L62:
	movzwl	30(%r11), %r14d
	subss	%xmm5, %xmm0
	movl	%r14d, %ecx
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ecx
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ecx
	andw	$31, %r13w
	jne	.L64
	movd	%ecx, %xmm11
	testw	$1023, %r14w
	je	.L66
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L65:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L65
	movl	$113, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ecx
	orl	%r14d, %ecx
	movd	%ecx, %xmm11
.L66:
	subss	%xmm6, %xmm11
	mulss	%xmm0, %xmm0
	xorl	%edx, %edx
	comiss	%xmm10, %xmm4
	mulss	%xmm11, %xmm11
	setnb	%dl
	xorl	%ecx, %ecx
	addl	%edx, %edx
	comiss	%xmm9, %xmm4
	setnb	%cl
	addss	%xmm11, %xmm0
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	comiss	%xmm8, %xmm4
	setnb	%cl
	sall	$2, %ecx
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	comiss	%xmm7, %xmm4
	setnb	%cl
	sall	$3, %ecx
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	comiss	%xmm3, %xmm4
	setnb	%cl
	sall	$4, %ecx
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	comiss	%xmm2, %xmm4
	setnb	%cl
	sall	$5, %ecx
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	comiss	%xmm1, %xmm4
	setnb	%cl
	sall	$6, %ecx
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	comiss	%xmm0, %xmm4
	setnb	%cl
	sall	$7, %ecx
	orl	%ecx, %edx
	testq	%r15, %r15
	je	.L68
	movl	%r12d, %ecx
	movq	%r12, %r14
	movl	$-2, %r13d
	subl	%ebx, %ecx
	subq	%rbx, %r14
	roll	%cl, %r13d
	andl	%edx, %r13d
	cmpq	$7, %r14
	cmovbe	%r13d, %edx
.L68:
	movq	%rbx, %rcx
	testl	%edx, %edx
	jne	.L74
	jmp	.L72
	.p2align 5
	.p2align 4,,10
	.p2align 3
.L265:
	shrl	%edx
	addq	$1, %rcx
.L74:
	testb	$1, %dl
	jne	.L73
	shrl	%edx
	addq	$1, %rcx
	.p2align 4
	.p2align 3
.L150:
	testb	$1, %dl
	je	.L265
.L73:
	leaq	(%r10,%rax), %r13
	cmpq	%r13, %rsi
	jb	.L70
	movq	%r12, (%rdi,%r13,8)
	movq	%rcx, 0(%rbp,%r13,8)
.L70:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
	shrl	%edx
	je	.L72
	addq	$1, %rcx
	jmp	.L150
	.p2align 4,,10
	.p2align 3
.L72:
	addq	$8, %rbx
	addq	$32, %r11
	cmpq	%r9, %rbx
	jne	.L76
	movq	(%rsp), %r15
.L77:
	leaq	3(%r9), %rdi
	cmpq	%rdi, 232(%rsp)
	jle	.L167
	movq	%r15, 208(%rsp)
	leaq	(%r15,%r9,4), %rcx
	movl	$113, %r11d
	cmpq	$0, 248(%rsp)
	sete	(%rsp)
	.p2align 4
	.p2align 3
.L130:
	movzwl	(%rcx), %r13d
	movl	%r13d, %ebx
	movl	%r13d, %ebp
	movl	%r13d, %edx
	sall	$16, %ebx
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$-2147483648, %ebx
	andw	$31, %bp
	jne	.L80
	movd	%ebx, %xmm0
	testw	$1023, %r13w
	je	.L82
	xorl	%ebp, %ebp
	.p2align 4
	.p2align 4
	.p2align 3
.L81:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L81
	movl	%r11d, %edx
	sall	$14, %r13d
	subl	%ebp, %edx
	andl	$8380416, %r13d
	sall	$23, %edx
	orl	%edx, %ebx
	orl	%r13d, %ebx
	movd	%ebx, %xmm0
.L82:
	movzwl	2(%rcx), %r13d
	subss	%xmm5, %xmm0
	movl	%r13d, %ebx
	movl	%r13d, %ebp
	movl	%r13d, %edx
	sall	$16, %ebx
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$-2147483648, %ebx
	andw	$31, %bp
	jne	.L84
	movd	%ebx, %xmm1
	testw	$1023, %r13w
	je	.L86
	xorl	%ebp, %ebp
	.p2align 4
	.p2align 4
	.p2align 3
.L85:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L85
	movl	%r11d, %edx
	sall	$14, %r13d
	subl	%ebp, %edx
	andl	$8380416, %r13d
	sall	$23, %edx
	orl	%edx, %ebx
	orl	%r13d, %ebx
	movd	%ebx, %xmm1
.L86:
	subss	%xmm6, %xmm1
	mulss	%xmm0, %xmm0
	movzwl	4(%rcx), %r14d
	leaq	1(%r9), %rbx
	movl	%r14d, %ebp
	movl	%r14d, %r13d
	movl	%r14d, %edx
	mulss	%xmm1, %xmm1
	sall	$16, %ebp
	andl	$1023, %edx
	shrw	$10, %r13w
	andl	$-2147483648, %ebp
	addss	%xmm1, %xmm0
	andw	$31, %r13w
	jne	.L88
	movd	%ebp, %xmm1
	testw	$1023, %r14w
	je	.L90
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L89:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L89
	movl	%r11d, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ebp
	orl	%r14d, %ebp
	movd	%ebp, %xmm1
.L90:
	movzwl	6(%rcx), %r14d
	subss	%xmm5, %xmm1
	movl	%r14d, %ebp
	movl	%r14d, %r13d
	movl	%r14d, %edx
	sall	$16, %ebp
	shrw	$10, %r13w
	andl	$1023, %edx
	andl	$-2147483648, %ebp
	andw	$31, %r13w
	jne	.L92
	movd	%ebp, %xmm2
	testw	$1023, %r14w
	je	.L94
	xorl	%r13d, %r13d
	.p2align 4
	.p2align 4
	.p2align 3
.L93:
	movl	%edx, %r14d
	addl	%edx, %edx
	addl	$1, %r13d
	testb	$4, %dh
	je	.L93
	movl	%r11d, %edx
	sall	$14, %r14d
	subl	%r13d, %edx
	andl	$8380416, %r14d
	sall	$23, %edx
	orl	%edx, %ebp
	orl	%r14d, %ebp
	movd	%ebp, %xmm2
.L94:
	subss	%xmm6, %xmm2
	mulss	%xmm1, %xmm1
	movzwl	8(%rcx), %r15d
	leaq	2(%r9), %rbp
	movl	%r15d, %r13d
	movl	%r15d, %r14d
	movl	%r15d, %edx
	mulss	%xmm2, %xmm2
	sall	$16, %r13d
	andl	$1023, %edx
	shrw	$10, %r14w
	andl	$-2147483648, %r13d
	addss	%xmm2, %xmm1
	andw	$31, %r14w
	jne	.L96
	movd	%r13d, %xmm2
	testw	$1023, %r15w
	je	.L98
	xorl	%r14d, %r14d
	.p2align 4
	.p2align 4
	.p2align 3
.L97:
	movl	%edx, %r15d
	addl	%edx, %edx
	addl	$1, %r14d
	testb	$4, %dh
	je	.L97
	movl	%r11d, %edx
	sall	$14, %r15d
	subl	%r14d, %edx
	andl	$8380416, %r15d
	sall	$23, %edx
	orl	%edx, %r13d
	orl	%r15d, %r13d
	movd	%r13d, %xmm2
.L98:
	movzwl	10(%rcx), %r15d
	subss	%xmm5, %xmm2
	movl	%r15d, %r13d
	movl	%r15d, %r14d
	movl	%r15d, %edx
	sall	$16, %r13d
	shrw	$10, %r14w
	andl	$1023, %edx
	andl	$-2147483648, %r13d
	andw	$31, %r14w
	jne	.L100
	movd	%r13d, %xmm3
	testw	$1023, %r15w
	je	.L102
	xorl	%r14d, %r14d
	.p2align 4
	.p2align 4
	.p2align 3
.L101:
	movl	%edx, %r15d
	addl	%edx, %edx
	addl	$1, %r14d
	testb	$4, %dh
	je	.L101
	movl	%r11d, %edx
	sall	$14, %r15d
	subl	%r14d, %edx
	andl	$8380416, %r15d
	sall	$23, %edx
	orl	%edx, %r13d
	orl	%r15d, %r13d
	movd	%r13d, %xmm3
.L102:
	subss	%xmm6, %xmm3
	mulss	%xmm2, %xmm2
	movzwl	12(%rcx), %r15d
	movl	%r15d, %r13d
	movl	%r15d, %r14d
	movl	%r15d, %edx
	mulss	%xmm3, %xmm3
	sall	$16, %r13d
	andl	$1023, %edx
	shrw	$10, %r14w
	andl	$-2147483648, %r13d
	addss	%xmm3, %xmm2
	andw	$31, %r14w
	jne	.L104
	movd	%r13d, %xmm3
	testw	$1023, %r15w
	je	.L106
	xorl	%r14d, %r14d
	.p2align 4
	.p2align 4
	.p2align 3
.L105:
	movl	%edx, %r15d
	addl	%edx, %edx
	addl	$1, %r14d
	testb	$4, %dh
	je	.L105
	movl	%r11d, %edx
	sall	$14, %r15d
	subl	%r14d, %edx
	andl	$8380416, %r15d
	sall	$23, %edx
	orl	%edx, %r13d
	orl	%r15d, %r13d
	movd	%r13d, %xmm3
.L106:
	movzwl	14(%rcx), %r15d
	subss	%xmm5, %xmm3
	movl	%r15d, %r13d
	movl	%r15d, %r14d
	movl	%r15d, %edx
	sall	$16, %r13d
	shrw	$10, %r14w
	andl	$1023, %edx
	andl	$-2147483648, %r13d
	andw	$31, %r14w
	jne	.L108
	movd	%r13d, %xmm7
	testw	$1023, %r15w
	je	.L110
	xorl	%r14d, %r14d
	.p2align 4
	.p2align 4
	.p2align 3
.L109:
	movl	%edx, %r15d
	addl	%edx, %edx
	addl	$1, %r14d
	testb	$4, %dh
	je	.L109
	movl	%r11d, %edx
	sall	$14, %r15d
	subl	%r14d, %edx
	andl	$8380416, %r15d
	sall	$23, %edx
	orl	%edx, %r13d
	orl	%r15d, %r13d
	movd	%r13d, %xmm7
.L110:
	mulss	%xmm3, %xmm3
	comiss	%xmm0, %xmm4
	subss	%xmm6, %xmm7
	mulss	%xmm7, %xmm7
	addss	%xmm7, %xmm3
	jb	.L112
	cmpq	%r9, %r12
	jne	.L114
	cmpb	$0, (%rsp)
	jne	.L114
	comiss	%xmm1, %xmm4
	jnb	.L115
	comiss	%xmm2, %xmm4
	jnb	.L116
.L261:
	comiss	%xmm3, %xmm4
	jb	.L118
.L117:
	cmpq	%rdi, %r12
	je	.L118
.L128:
	movabsq	$9223372036854775806, %rbx
	leaq	(%r10,%rax), %rdx
	cmpq	%rdx, %rbx
	jb	.L129
	movq	192(%rsp), %rbx
	movq	%r12, (%rbx,%rdx,8)
	movq	200(%rsp), %rbx
	movq	%rdi, (%rbx,%rdx,8)
.L129:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L118:
	leaq	4(%r9), %rdx
	addq	$16, %rcx
	addq	$7, %r9
	cmpq	%r9, 232(%rsp)
	jle	.L266
	movq	%rdx, %r9
	leaq	3(%rdx), %rdi
	jmp	.L130
	.p2align 4,,10
	.p2align 3
.L64:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm11
	jmp	.L66
	.p2align 4,,10
	.p2align 3
.L60:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm0
	jmp	.L62
	.p2align 4,,10
	.p2align 3
.L56:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm1
	jmp	.L58
	.p2align 4,,10
	.p2align 3
.L52:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm0
	jmp	.L54
	.p2align 4,,10
	.p2align 3
.L48:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm0
	jmp	.L50
	.p2align 4,,10
	.p2align 3
.L44:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm2
	jmp	.L46
	.p2align 4,,10
	.p2align 3
.L40:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm0
	jmp	.L42
	.p2align 4,,10
	.p2align 3
.L36:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm3
	jmp	.L38
	.p2align 4,,10
	.p2align 3
.L32:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm0
	jmp	.L34
	.p2align 4,,10
	.p2align 3
.L28:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm7
	jmp	.L30
	.p2align 4,,10
	.p2align 3
.L24:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm0
	jmp	.L26
	.p2align 4,,10
	.p2align 3
.L20:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm8
	jmp	.L22
	.p2align 4,,10
	.p2align 3
.L16:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm0
	jmp	.L18
	.p2align 4,,10
	.p2align 3
.L12:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm10
	jmp	.L14
	.p2align 4,,10
	.p2align 3
.L8:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm0
	jmp	.L10
	.p2align 4,,10
	.p2align 3
.L4:
	sall	$13, %edx
	orl	%edx, %ecx
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ecx, %edx
	orl	$2139095040, %ecx
	cmpw	$31, %r13w
	cmove	%ecx, %edx
	movd	%edx, %xmm9
	jmp	.L6
	.p2align 4,,10
	.p2align 3
.L263:
	xorl	%eax, %eax
	comiss	%xmm0, %xmm4
	ja	.L2
.L3:
	cmpq	%rax, %r8
	jle	.L1
	movq	192(%rsp), %rcx
	movq	200(%rsp), %r9
	addq	%r10, %rax
	addq	%r10, %r8
	movabsq	$9223372036854775806, %rdx
	.p2align 5
	.p2align 4
	.p2align 3
.L147:
	cmpq	%rax, %rdx
	jb	.L146
	movq	$-1, (%rcx,%rax,8)
	movq	$-1, (%r9,%rax,8)
.L146:
	addq	$1, %rax
	cmpq	%r8, %rax
	jne	.L147
.L1:
	movaps	16(%rsp), %xmm6
	movaps	32(%rsp), %xmm7
	movaps	48(%rsp), %xmm8
	movaps	64(%rsp), %xmm9
	movaps	80(%rsp), %xmm10
	movaps	96(%rsp), %xmm11
	addq	$120, %rsp
	.cfi_remember_state
	.cfi_restore 28
	.cfi_restore 27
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
.L114:
	.cfi_restore_state
	movabsq	$9223372036854775806, %r15
	leaq	(%r10,%rax), %rdx
	cmpq	%rdx, %r15
	jb	.L119
	movq	192(%rsp), %r15
	movq	%r12, (%r15,%rdx,8)
	movq	200(%rsp), %r15
	movq	%r9, (%r15,%rdx,8)
.L119:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L112:
	comiss	%xmm1, %xmm4
	jb	.L120
	cmpq	%rbx, %r12
	jne	.L115
	cmpb	$0, (%rsp)
	je	.L267
.L115:
	movabsq	$9223372036854775806, %r15
	leaq	(%r10,%rax), %rdx
	cmpq	%rdx, %r15
	jb	.L123
	movq	192(%rsp), %r15
	movq	%r12, (%r15,%rdx,8)
	movq	200(%rsp), %r15
	movq	%rbx, (%r15,%rdx,8)
.L123:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L120:
	comiss	%xmm2, %xmm4
	jb	.L124
	cmpq	$0, 248(%rsp)
	jne	.L122
.L116:
	movabsq	$9223372036854775806, %rbx
	leaq	(%r10,%rax), %rdx
	cmpq	%rdx, %rbx
	jb	.L126
	movq	192(%rsp), %rbx
	movq	%r12, (%rbx,%rdx,8)
	movq	200(%rsp), %rbx
	movq	%rbp, (%rbx,%rdx,8)
.L126:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L124:
	comiss	%xmm3, %xmm4
	jb	.L118
	cmpq	$0, 248(%rsp)
	je	.L128
	jmp	.L117
	.p2align 4,,10
	.p2align 3
.L108:
	sall	$13, %edx
	orl	%edx, %r13d
	leal	112(%r14), %edx
	sall	$23, %edx
	orl	%r13d, %edx
	orl	$2139095040, %r13d
	cmpw	$31, %r14w
	cmove	%r13d, %edx
	movd	%edx, %xmm7
	jmp	.L110
	.p2align 4,,10
	.p2align 3
.L104:
	sall	$13, %edx
	orl	%edx, %r13d
	leal	112(%r14), %edx
	sall	$23, %edx
	orl	%r13d, %edx
	orl	$2139095040, %r13d
	cmpw	$31, %r14w
	cmove	%r13d, %edx
	movd	%edx, %xmm3
	jmp	.L106
	.p2align 4,,10
	.p2align 3
.L100:
	sall	$13, %edx
	orl	%edx, %r13d
	leal	112(%r14), %edx
	sall	$23, %edx
	orl	%r13d, %edx
	orl	$2139095040, %r13d
	cmpw	$31, %r14w
	cmove	%r13d, %edx
	movd	%edx, %xmm3
	jmp	.L102
	.p2align 4,,10
	.p2align 3
.L96:
	sall	$13, %edx
	orl	%edx, %r13d
	leal	112(%r14), %edx
	sall	$23, %edx
	orl	%r13d, %edx
	orl	$2139095040, %r13d
	cmpw	$31, %r14w
	cmove	%r13d, %edx
	movd	%edx, %xmm2
	jmp	.L98
	.p2align 4,,10
	.p2align 3
.L92:
	sall	$13, %edx
	orl	%edx, %ebp
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ebp, %edx
	orl	$2139095040, %ebp
	cmpw	$31, %r13w
	cmove	%ebp, %edx
	movd	%edx, %xmm2
	jmp	.L94
	.p2align 4,,10
	.p2align 3
.L88:
	sall	$13, %edx
	orl	%edx, %ebp
	leal	112(%r13), %edx
	sall	$23, %edx
	orl	%ebp, %edx
	orl	$2139095040, %ebp
	cmpw	$31, %r13w
	cmove	%ebp, %edx
	movd	%edx, %xmm1
	jmp	.L90
	.p2align 4,,10
	.p2align 3
.L84:
	sall	$13, %edx
	orl	%edx, %ebx
	leal	112(%rbp), %edx
	sall	$23, %edx
	orl	%ebx, %edx
	orl	$2139095040, %ebx
	cmpw	$31, %bp
	cmove	%ebx, %edx
	movd	%edx, %xmm1
	jmp	.L86
	.p2align 4,,10
	.p2align 3
.L80:
	sall	$13, %edx
	orl	%edx, %ebx
	leal	112(%rbp), %edx
	sall	$23, %edx
	orl	%ebx, %edx
	orl	$2139095040, %ebx
	cmpw	$31, %bp
	cmove	%ebx, %edx
	movd	%edx, %xmm0
	jmp	.L82
.L267:
	comiss	%xmm2, %xmm4
	jb	.L261
	.p2align 4
	.p2align 3
.L122:
	cmpq	%rbp, %r12
	jne	.L116
	jmp	.L261
.L266:
	movq	208(%rsp), %r15
.L79:
	cmpq	%rdx, 232(%rsp)
	jle	.L131
	cmpq	$0, 248(%rsp)
	movl	$113, %edi
	movq	232(%rsp), %r11
	movabsq	$9223372036854775806, %r13
	sete	%bpl
	.p2align 4
	.p2align 3
.L144:
	movzwl	(%r15,%rdx,4), %r14d
	movl	%r14d, %r9d
	movl	%r14d, %ebx
	movl	%r14d, %ecx
	sall	$16, %r9d
	shrw	$10, %bx
	andl	$1023, %ecx
	andl	$-2147483648, %r9d
	andw	$31, %bx
	jne	.L132
	movd	%r9d, %xmm0
	testw	$1023, %r14w
	je	.L134
	xorl	%ebx, %ebx
	.p2align 4
	.p2align 4
	.p2align 3
.L133:
	movl	%ecx, %r14d
	addl	%ecx, %ecx
	addl	$1, %ebx
	testb	$4, %ch
	je	.L133
	movl	%edi, %ecx
	sall	$14, %r14d
	subl	%ebx, %ecx
	andl	$8380416, %r14d
	sall	$23, %ecx
	orl	%ecx, %r9d
	orl	%r14d, %r9d
	movd	%r9d, %xmm0
.L134:
	movzwl	2(%r15,%rdx,4), %r14d
	subss	%xmm5, %xmm0
	movl	%r14d, %r9d
	movl	%r14d, %ebx
	movl	%r14d, %ecx
	sall	$16, %r9d
	shrw	$10, %bx
	andl	$1023, %ecx
	andl	$-2147483648, %r9d
	andw	$31, %bx
	jne	.L136
	movd	%r9d, %xmm1
	testw	$1023, %r14w
	je	.L138
	xorl	%ebx, %ebx
	.p2align 4
	.p2align 4
	.p2align 3
.L137:
	movl	%ecx, %r14d
	addl	%ecx, %ecx
	addl	$1, %ebx
	testb	$4, %ch
	je	.L137
	movl	%edi, %ecx
	sall	$14, %r14d
	subl	%ebx, %ecx
	andl	$8380416, %r14d
	sall	$23, %ecx
	orl	%ecx, %r9d
	orl	%r14d, %r9d
	movd	%r9d, %xmm1
.L138:
	subss	%xmm6, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm4
	jb	.L140
	cmpq	%rdx, %r12
	jne	.L186
	testb	%bpl, %bpl
	jne	.L186
.L140:
	addq	$1, %rdx
	cmpq	%rdx, %r11
	jne	.L144
.L131:
	movzbl	8(%rsp), %ecx
	movq	$1, 8(%rsp)
	xorl	$1, %ecx
	cmpq	%rax, %r8
	setg	%dl
	xorl	%ebx, %ebx
	testb	%dl, %cl
	je	.L3
	movq	224(%rsp), %rdi
	movq	%rdi, 232(%rsp)
	jmp	.L145
	.p2align 4,,10
	.p2align 3
.L136:
	sall	$13, %ecx
	orl	%ecx, %r9d
	leal	112(%rbx), %ecx
	sall	$23, %ecx
	orl	%r9d, %ecx
	orl	$2139095040, %r9d
	cmpw	$31, %bx
	cmove	%r9d, %ecx
	movd	%ecx, %xmm1
	jmp	.L138
	.p2align 4,,10
	.p2align 3
.L132:
	sall	$13, %ecx
	orl	%ecx, %r9d
	leal	112(%rbx), %ecx
	sall	$23, %ecx
	orl	%r9d, %ecx
	orl	$2139095040, %r9d
	cmpw	$31, %bx
	cmove	%r9d, %ecx
	movd	%ecx, %xmm0
	jmp	.L134
.L186:
	leaq	(%r10,%rax), %rcx
	cmpq	%rcx, %r13
	jb	.L143
	movq	192(%rsp), %rbx
	movq	%r12, (%rbx,%rcx,8)
	movq	200(%rsp), %rbx
	movq	%rdx, (%rbx,%rcx,8)
.L143:
	addq	$1, %rax
	cmpq	%rax, %r8
	jne	.L140
	jmp	.L1
.L264:
	movq	%rbx, %r9
	jmp	.L77
.L167:
	movq	%r9, %rdx
	jmp	.L79
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
