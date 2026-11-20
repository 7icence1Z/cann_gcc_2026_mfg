	.file	"asm_new_d3_f32_O1.cpp"
	.text
	.section	.text$_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb,"x"
	.linkonce discard
	.globl	_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb
	.def	_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb;	.scl	2;	.type	32;	.endef
_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb:
.LFB1108:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	pushq	%r14
	.cfi_def_cfa_offset 24
	.cfi_offset 14, -24
	pushq	%r13
	.cfi_def_cfa_offset 32
	.cfi_offset 13, -32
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
	pushq	%rbx
	.cfi_def_cfa_offset 72
	.cfi_offset 3, -72
	subq	$248, %rsp
	.cfi_def_cfa_offset 320
	movaps	%xmm6, 80(%rsp)
	movaps	%xmm7, 96(%rsp)
	movaps	%xmm8, 112(%rsp)
	movaps	%xmm9, 128(%rsp)
	movaps	%xmm10, 144(%rsp)
	movaps	%xmm11, 160(%rsp)
	movaps	%xmm12, 176(%rsp)
	movaps	%xmm13, 192(%rsp)
	movaps	%xmm14, 208(%rsp)
	movaps	%xmm15, 224(%rsp)
	.cfi_offset 23, -240
	.cfi_offset 24, -224
	.cfi_offset 25, -208
	.cfi_offset 26, -192
	.cfi_offset 27, -176
	.cfi_offset 28, -160
	.cfi_offset 29, -144
	.cfi_offset 30, -128
	.cfi_offset 31, -112
	.cfi_offset 32, -96
	movq	%rcx, %r10
	movq	%rdx, 328(%rsp)
	movss	360(%rsp), %xmm9
	movss	368(%rsp), %xmm10
	movss	376(%rsp), %xmm11
	movss	392(%rsp), %xmm12
	movq	400(%rsp), %r11
	movq	416(%rsp), %r15
	movq	424(%rsp), %r14
	movq	432(%rsp), %rbx
	movq	440(%rsp), %r12
	movq	448(%rsp), %rsi
	movq	456(%rsp), %r13
	movl	464(%rsp), %eax
	movl	488(%rsp), %ecx
	movzbl	408(%rsp), %edi
	movb	%dil, 8(%rsp)
	movq	%r10, %rdi
	imulq	%r11, %rdi
	movss	384(%rsp), %xmm1
	pxor	%xmm0, %xmm0
	comiss	%xmm0, %xmm1
	jbe	.L119
.L2:
	cmpq	$0, 480(%rsp)
	setg	%dl
	testb	%al, %dl
	je	.L87
	movq	328(%rsp), %rax
	cmpq	%rax, 472(%rsp)
	jle	.L87
	movq	328(%rsp), %rax
	leaq	(%rax,%rax,2), %rax
	movq	352(%rsp), %rcx
	leaq	(%rcx,%rax,4), %rax
	movq	328(%rsp), %rdx
	movl	$0, %ecx
	movzbl	8(%rsp), %r9d
	xorl	$1, %r9d
	movq	472(%rsp), %rbp
	jmp	.L11
.L119:
	comiss	%xmm0, %xmm12
	ja	.L2
	movl	$0, %r8d
.L3:
	cmpq	%r8, %r11
	jle	.L1
	addq	%rdi, %r8
	addq	%rdi, %r11
	jmp	.L77
.L87:
	testq	%r11, %r11
	jle	.L1
	testb	%cl, %cl
	movq	328(%rsp), %rax
	cmovne	480(%rsp), %rax
	movq	%rax, 64(%rsp)
	movq	%r8, %rcx
	cmovne	472(%rsp), %rcx
	movq	$0, 56(%rsp)
	movl	$0, %r8d
	movq	%rcx, %rbp
	movq	%r15, 416(%rsp)
	movq	328(%rsp), %r15
.L73:
	cmpq	$0, 56(%rsp)
	movq	64(%rsp), %rcx
	cmove	%rbp, %rcx
	movq	%rcx, 40(%rsp)
	leaq	7(%r15), %rax
	cmpq	%rax, %rcx
	jle	.L112
	leaq	(%r15,%r15,2), %rax
	movq	352(%rsp), %rdx
	leaq	(%rdx,%rax,4), %rdx
	movq	$-8, %rax
	subq	%r15, %rax
	addq	%rcx, %rax
	andq	$-8, %rax
	leaq	8(%r15,%rax), %r9
	movq	%rbp, 72(%rsp)
	movq	%r9, 48(%rsp)
	movq	416(%rsp), %rbp
	jmp	.L40
.L9:
	addq	$1, %rdx
	addq	$12, %rax
	cmpq	%rdx, %rbp
	jle	.L120
.L11:
	movss	(%rax), %xmm1
	subss	%xmm9, %xmm1
	movss	4(%rax), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rax), %xmm0
	subss	%xmm11, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm12
	jb	.L9
	cmpq	%rdx, %r10
	setne	%r8b
	orl	%r9d, %r8d
	movzbl	%r8b, %r8d
	addq	%r8, %rcx
	jmp	.L9
.L120:
	cmpq	%r11, %rcx
	cmovg	%r11, %rcx
	testq	%rcx, %rcx
	jle	.L83
	movq	352(%rsp), %rax
	movl	$0, %edx
	movl	$0, %r8d
	movzbl	8(%rsp), %ebp
	xorl	$1, %ebp
	movq	%r11, 400(%rsp)
	movq	480(%rsp), %r11
	jmp	.L18
.L122:
	movq	%rdx, (%r14,%r9,8)
.L17:
	addq	$1, %r8
.L13:
	addq	$1, %rdx
	addq	$12, %rax
	cmpq	%rdx, %r11
	jle	.L113
	cmpq	%rcx, %r8
	jge	.L121
.L18:
	movss	(%rax), %xmm0
	subss	%xmm9, %xmm0
	movss	4(%rax), %xmm1
	subss	%xmm10, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rax), %xmm0
	subss	%xmm11, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm12
	jb	.L13
	testb	%bpl, %bpl
	jne	.L90
	cmpq	%rdx, %r10
	je	.L13
.L90:
	leaq	(%rdi,%r8), %r9
	cmpq	%rbx, %r9
	jl	.L16
	cmpq	%r12, %r9
	jge	.L16
	movq	%r10, (%r15,%r9,8)
.L16:
	cmpq	%rsi, %r9
	jl	.L17
	cmpq	%r13, %r9
	jl	.L122
	jmp	.L17
.L121:
	movq	400(%rsp), %r11
.L12:
	cmpq	%r8, %r11
	jle	.L1
	movl	$0, %ecx
	movq	328(%rsp), %rax
	movq	%rax, 16(%rsp)
	movzbl	8(%rsp), %ebp
	xorl	$1, %ebp
	movq	%r15, 416(%rsp)
	jmp	.L29
.L83:
	movl	$0, %r8d
	jmp	.L12
.L113:
	movq	400(%rsp), %r11
	jmp	.L12
.L84:
	movq	16(%rsp), %r15
	movl	$0, %edx
	jmp	.L20
.L26:
	addq	$1, %r8
	cmpq	%r8, %r11
	je	.L1
.L22:
	addq	$1, %rdx
	addq	$12, %rax
	cmpq	%rdx, %r15
	je	.L123
.L28:
	movss	(%rax), %xmm0
	subss	%xmm9, %xmm0
	movss	4(%rax), %xmm1
	subss	%xmm10, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rax), %xmm0
	subss	%xmm11, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm12
	jb	.L22
	testb	%bpl, %bpl
	jne	.L92
	cmpq	%rdx, %r10
	je	.L22
.L92:
	leaq	(%rdi,%r8), %rcx
	cmpq	%rbx, %rcx
	jl	.L25
	cmpq	%r12, %rcx
	jge	.L25
	movq	416(%rsp), %r9
	movq	%r10, (%r9,%rcx,8)
.L25:
	cmpq	%rsi, %rcx
	jl	.L26
	cmpq	%r13, %rcx
	jge	.L26
	movq	%rdx, (%r14,%rcx,8)
	jmp	.L26
.L123:
	movq	8(%rsp), %rcx
.L21:
	addq	$1, %rcx
	cmpq	$1, %rcx
	jg	.L114
	cmpq	%r11, %r8
	jge	.L124
.L29:
	testq	%rcx, %rcx
	jne	.L84
	movq	472(%rsp), %rdx
	movq	480(%rsp), %r15
.L20:
	cmpq	%rdx, %r15
	jle	.L21
	leaq	(%rdx,%rdx,2), %rax
	movq	352(%rsp), %r9
	leaq	(%r9,%rax,4), %rax
	movq	%rcx, 8(%rsp)
	jmp	.L28
.L124:
	movq	416(%rsp), %r15
	jmp	.L3
.L37:
	addq	$8, %r15
	addq	$96, %rdx
	movq	48(%rsp), %rax
	cmpq	%rax, %r15
	je	.L125
.L40:
	movss	(%rdx), %xmm1
	subss	%xmm9, %xmm1
	movss	4(%rdx), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm1
	movss	%xmm1, 36(%rsp)
	movss	8(%rdx), %xmm7
	subss	%xmm11, %xmm7
	movss	12(%rdx), %xmm13
	subss	%xmm9, %xmm13
	movss	16(%rdx), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm13, %xmm13
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm13
	movss	20(%rdx), %xmm8
	subss	%xmm11, %xmm8
	movss	24(%rdx), %xmm15
	subss	%xmm9, %xmm15
	movss	28(%rdx), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm15, %xmm15
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm15
	movss	32(%rdx), %xmm14
	subss	%xmm11, %xmm14
	movss	36(%rdx), %xmm1
	subss	%xmm9, %xmm1
	movss	40(%rdx), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm0, %xmm0
	movaps	%xmm1, %xmm5
	addss	%xmm0, %xmm5
	movss	%xmm5, 32(%rsp)
	movss	44(%rdx), %xmm6
	subss	%xmm11, %xmm6
	movss	48(%rdx), %xmm1
	subss	%xmm9, %xmm1
	movss	52(%rdx), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm0, %xmm0
	movaps	%xmm1, %xmm3
	addss	%xmm0, %xmm3
	movss	%xmm3, 28(%rsp)
	movss	56(%rdx), %xmm5
	subss	%xmm11, %xmm5
	movss	60(%rdx), %xmm1
	subss	%xmm9, %xmm1
	movss	64(%rdx), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm0, %xmm0
	movaps	%xmm1, %xmm4
	addss	%xmm0, %xmm4
	movss	%xmm4, 16(%rsp)
	movss	68(%rdx), %xmm4
	subss	%xmm11, %xmm4
	movss	72(%rdx), %xmm3
	subss	%xmm9, %xmm3
	movss	76(%rdx), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm3, %xmm3
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm3
	movss	80(%rdx), %xmm2
	subss	%xmm11, %xmm2
	movss	84(%rdx), %xmm1
	subss	%xmm9, %xmm1
	movss	88(%rdx), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm1
	movss	92(%rdx), %xmm0
	subss	%xmm11, %xmm0
	mulss	%xmm14, %xmm14
	addss	%xmm15, %xmm14
	comiss	%xmm14, %xmm12
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$2, %ecx
	mulss	%xmm8, %xmm8
	addss	%xmm13, %xmm8
	comiss	%xmm8, %xmm12
	setnb	%al
	movzbl	%al, %eax
	addl	%eax, %eax
	orl	%ecx, %eax
	mulss	%xmm7, %xmm7
	addss	36(%rsp), %xmm7
	comiss	%xmm7, %xmm12
	setnb	%cl
	movzbl	%cl, %ecx
	orl	%ecx, %eax
	mulss	%xmm6, %xmm6
	addss	32(%rsp), %xmm6
	comiss	%xmm6, %xmm12
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$3, %ecx
	orl	%ecx, %eax
	mulss	%xmm5, %xmm5
	addss	28(%rsp), %xmm5
	comiss	%xmm5, %xmm12
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$4, %ecx
	orl	%ecx, %eax
	mulss	%xmm4, %xmm4
	addss	16(%rsp), %xmm4
	comiss	%xmm4, %xmm12
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$5, %ecx
	orl	%ecx, %eax
	mulss	%xmm2, %xmm2
	addss	%xmm3, %xmm2
	comiss	%xmm2, %xmm12
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$6, %ecx
	orl	%ecx, %eax
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm12
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$7, %ecx
	orl	%ecx, %eax
	cmpb	$0, 8(%rsp)
	je	.L33
	movq	%r10, %rcx
	subq	%r15, %rcx
	movq	%rcx, 16(%rsp)
	movl	%r10d, %r9d
	subl	%r15d, %r9d
	movl	%r9d, %ecx
	movl	$-2, %r9d
	roll	%cl, %r9d
	andl	%eax, %r9d
	cmpq	$7, 16(%rsp)
	cmovbe	%r9d, %eax
.L33:
	movq	%r15, %r9
	testl	%eax, %eax
	jne	.L38
	jmp	.L37
.L125:
	movq	72(%rsp), %rbp
	movq	%rax, %r9
.L41:
	leaq	3(%r9), %rax
	cmpq	%rax, 40(%rsp)
	jle	.L85
	leaq	(%r9,%r9,2), %rax
	movq	352(%rsp), %rcx
	leaq	(%rcx,%rax,4), %rax
	movzbl	8(%rsp), %r15d
	xorl	$1, %r15d
	movq	%rbp, 16(%rsp)
	movq	%r14, 424(%rsp)
	jmp	.L65
.L112:
	movq	%r15, %r9
	jmp	.L41
.L94:
	leaq	(%rdi,%r8), %rcx
	cmpq	%rbx, %rcx
	jl	.L48
	cmpq	%r12, %rcx
	jge	.L48
	movq	416(%rsp), %r14
	movq	%r10, (%r14,%rcx,8)
.L48:
	cmpq	%rsi, %rcx
	jl	.L49
	cmpq	%r13, %rcx
	jge	.L49
	movq	424(%rsp), %r14
	movq	%r9, (%r14,%rcx,8)
.L49:
	addq	$1, %r8
	cmpq	%r8, %r11
	je	.L1
.L44:
	comiss	%xmm1, %xmm12
	jb	.L50
	cmpq	%r10, %rbp
	jne	.L80
	testb	%r15b, %r15b
	je	.L50
.L80:
	leaq	(%r8,%rdi), %rcx
	cmpq	%rbx, %rcx
	jl	.L53
	cmpq	%r12, %rcx
	jge	.L53
	movq	416(%rsp), %r14
	movq	%r10, (%r14,%rcx,8)
.L53:
	cmpq	%rsi, %rcx
	jl	.L54
	cmpq	%r13, %rcx
	jge	.L54
	movq	424(%rsp), %r14
	movq	%rbp, (%r14,%rcx,8)
.L54:
	addq	$1, %r8
	cmpq	%r8, %r11
	je	.L1
.L50:
	subss	%xmm9, %xmm2
	movaps	%xmm2, %xmm1
	movaps	%xmm8, %xmm2
	subss	%xmm10, %xmm2
	mulss	%xmm1, %xmm1
	mulss	%xmm2, %xmm2
	addss	%xmm2, %xmm1
	subss	%xmm11, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm12
	jb	.L55
	leaq	2(%rdx), %rbp
	cmpq	%r10, %rbp
	jne	.L97
	testb	%r15b, %r15b
	je	.L55
.L97:
	leaq	(%r8,%rdi), %rcx
	cmpq	%rbx, %rcx
	jl	.L58
	cmpq	%r12, %rcx
	jge	.L58
	movq	416(%rsp), %r14
	movq	%r10, (%r14,%rcx,8)
.L58:
	cmpq	%rsi, %rcx
	jl	.L59
	cmpq	%r13, %rcx
	jge	.L59
	movq	424(%rsp), %r14
	movq	%rbp, (%r14,%rcx,8)
.L59:
	addq	$1, %r8
	cmpq	%r8, %r11
	je	.L1
.L55:
	subss	%xmm9, %xmm5
	subss	%xmm10, %xmm7
	mulss	%xmm5, %xmm5
	mulss	%xmm7, %xmm7
	addss	%xmm7, %xmm5
	subss	%xmm11, %xmm6
	mulss	%xmm6, %xmm6
	addss	%xmm5, %xmm6
	comiss	%xmm6, %xmm12
	jb	.L60
	addq	$3, %rdx
	cmpq	%rdx, %r10
	jne	.L99
	testb	%r15b, %r15b
	je	.L60
.L99:
	leaq	(%r8,%rdi), %rcx
	cmpq	%rbx, %rcx
	jl	.L63
	cmpq	%r12, %rcx
	jge	.L63
	movq	416(%rsp), %r14
	movq	%r10, (%r14,%rcx,8)
.L63:
	cmpq	%rsi, %rcx
	jl	.L64
	cmpq	%r13, %rcx
	jge	.L64
	movq	424(%rsp), %r14
	movq	%rdx, (%r14,%rcx,8)
.L64:
	addq	$1, %r8
	cmpq	%r8, %r11
	je	.L1
.L60:
	leaq	4(%r9), %rdx
	addq	$48, %rax
	addq	$7, %r9
	cmpq	%r9, 40(%rsp)
	jle	.L126
	movq	%rdx, %r9
.L65:
	movq	%r9, %rdx
	movss	(%rax), %xmm4
	subss	%xmm9, %xmm4
	movss	4(%rax), %xmm0
	subss	%xmm10, %xmm0
	mulss	%xmm4, %xmm4
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm4
	movss	8(%rax), %xmm3
	subss	%xmm11, %xmm3
	leaq	1(%r9), %rbp
	movss	12(%rax), %xmm0
	subss	%xmm9, %xmm0
	movss	16(%rax), %xmm1
	subss	%xmm10, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	20(%rax), %xmm0
	subss	%xmm11, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm1
	movss	24(%rax), %xmm2
	movss	28(%rax), %xmm8
	movss	32(%rax), %xmm0
	movss	36(%rax), %xmm5
	movss	40(%rax), %xmm7
	movss	44(%rax), %xmm6
	mulss	%xmm3, %xmm3
	addss	%xmm4, %xmm3
	comiss	%xmm3, %xmm12
	jb	.L44
	testb	%r15b, %r15b
	jne	.L94
	cmpq	%r9, %r10
	jne	.L94
	comiss	%xmm1, %xmm12
	jnb	.L80
	jmp	.L50
.L126:
	movq	16(%rsp), %rbp
	movq	424(%rsp), %r14
.L43:
	movq	40(%rsp), %rcx
	cmpq	%rdx, %rcx
	jle	.L66
	leaq	(%rdx,%rdx,2), %rax
	movq	352(%rsp), %r9
	leaq	(%r9,%rax,4), %rax
	movzbl	8(%rsp), %r9d
	xorl	$1, %r9d
	movq	%rbp, 16(%rsp)
	jmp	.L72
.L85:
	movq	%r9, %rdx
	jmp	.L43
.L71:
	addq	$1, %r8
	cmpq	%r8, %r11
	je	.L1
.L67:
	addq	$1, %rdx
	addq	$12, %rax
	cmpq	%rcx, %rdx
	je	.L127
.L72:
	movss	(%rax), %xmm0
	subss	%xmm9, %xmm0
	movss	4(%rax), %xmm1
	subss	%xmm10, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rax), %xmm0
	subss	%xmm11, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm12
	jb	.L67
	testb	%r9b, %r9b
	jne	.L101
	cmpq	%rdx, %r10
	je	.L67
.L101:
	leaq	(%rdi,%r8), %r15
	cmpq	%rbx, %r15
	jl	.L70
	cmpq	%r12, %r15
	jge	.L70
	movq	416(%rsp), %rbp
	movq	%r10, 0(%rbp,%r15,8)
.L70:
	cmpq	%rsi, %r15
	jl	.L71
	cmpq	%r13, %r15
	jge	.L71
	movq	%rdx, (%r14,%r15,8)
	jmp	.L71
.L127:
	movq	16(%rsp), %rbp
.L66:
	addq	$1, 56(%rsp)
	movq	56(%rsp), %rax
	movl	$0, %r15d
	cmpq	$1, %rax
	jg	.L117
	cmpq	%r11, %r8
	jl	.L73
	movq	416(%rsp), %r15
	jmp	.L3
.L76:
	addq	$1, %r8
	cmpq	%r8, %r11
	je	.L1
.L77:
	movq	%r8, %rax
	cmpq	%rbx, %r8
	jl	.L75
	cmpq	%r12, %r8
	jge	.L75
	movq	$-1, (%r15,%r8,8)
.L75:
	cmpq	%rsi, %rax
	jl	.L76
	cmpq	%r13, %rax
	jge	.L76
	movq	$-1, (%r14,%r8,8)
	jmp	.L76
.L114:
	movq	416(%rsp), %r15
	jmp	.L3
.L117:
	movq	416(%rsp), %r15
	jmp	.L3
	.p2align 4
.L34:
	shrl	%eax
	addq	$1, %r9
.L38:
	testb	$1, %al
	je	.L34
	leaq	(%rdi,%r8), %rcx
	cmpq	%rbx, %rcx
	jl	.L35
	cmpq	%r12, %rcx
	jge	.L35
	movq	%r10, 0(%rbp,%rcx,8)
.L35:
	cmpq	%rsi, %rcx
	jl	.L36
	cmpq	%r13, %rcx
	jge	.L36
	movq	%r9, (%r14,%rcx,8)
.L36:
	addq	$1, %r8
	cmpq	%r8, %r11
	je	.L1
	shrl	%eax
	je	.L37
	addq	$1, %r9
	jmp	.L38
.L1:
	movaps	80(%rsp), %xmm6
	movaps	96(%rsp), %xmm7
	movaps	112(%rsp), %xmm8
	movaps	128(%rsp), %xmm9
	movaps	144(%rsp), %xmm10
	movaps	160(%rsp), %xmm11
	movaps	176(%rsp), %xmm12
	movaps	192(%rsp), %xmm13
	movaps	208(%rsp), %xmm14
	movaps	224(%rsp), %xmm15
	addq	$248, %rsp
	.cfi_restore 32
	.cfi_restore 31
	.cfi_restore 30
	.cfi_restore 29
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
	.cfi_endproc
.LFE1108:
	.text
	.globl	probe_new_d3_f32_O1
	.def	probe_new_d3_f32_O1;	.scl	2;	.type	32;	.endef
probe_new_d3_f32_O1:
.LFB1062:
	.cfi_startproc
	subq	$184, %rsp
	.cfi_def_cfa_offset 192
	movq	%rcx, %r10
	movq	%r9, %rcx
	movl	$0, 168(%rsp)
	movq	$0, 160(%rsp)
	movq	$0, 152(%rsp)
	movl	$0, 144(%rsp)
	movabsq	$9223372036854775807, %rax
	movq	%rax, 136(%rsp)
	movq	$0, 128(%rsp)
	movq	%rax, 120(%rsp)
	movq	$0, 112(%rsp)
	movq	%rdx, 104(%rsp)
	movq	%r10, 96(%rsp)
	cmpq	$0, 248(%rsp)
	setne	%al
	movzbl	%al, %eax
	movl	%eax, 88(%rsp)
	movq	240(%rsp), %rax
	movq	%rax, 80(%rsp)
	movss	288(%rsp), %xmm0
	movss	%xmm0, 72(%rsp)
	movss	280(%rsp), %xmm0
	movss	%xmm0, 64(%rsp)
	movss	272(%rsp), %xmm0
	movss	%xmm0, 56(%rsp)
	movss	264(%rsp), %xmm0
	movss	%xmm0, 48(%rsp)
	movss	256(%rsp), %xmm0
	movss	%xmm0, 40(%rsp)
	movq	%r8, 32(%rsp)
	movl	$0, %r9d
	movq	232(%rsp), %r8
	movq	224(%rsp), %rdx
	call	_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb
	addq	$184, %rsp
	.cfi_def_cfa_offset 8
	ret
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
