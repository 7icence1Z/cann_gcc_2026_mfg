	.file	"asm_new_d2_f32_O1.cpp"
	.text
	.section	.text$_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb,"x"
	.linkonce discard
	.globl	_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb
	.def	_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb;	.scl	2;	.type	32;	.endef
_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb:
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
	subq	$232, %rsp
	.cfi_def_cfa_offset 304
	movaps	%xmm6, 64(%rsp)
	movaps	%xmm7, 80(%rsp)
	movaps	%xmm8, 96(%rsp)
	movaps	%xmm9, 112(%rsp)
	movaps	%xmm10, 128(%rsp)
	movaps	%xmm11, 144(%rsp)
	movaps	%xmm12, 160(%rsp)
	movaps	%xmm13, 176(%rsp)
	movaps	%xmm14, 192(%rsp)
	movaps	%xmm15, 208(%rsp)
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
	movq	%rcx, %r9
	movq	%rdx, 312(%rsp)
	movss	344(%rsp), %xmm7
	movss	352(%rsp), %xmm8
	movss	376(%rsp), %xmm9
	movq	384(%rsp), %r10
	movq	400(%rsp), %r13
	movq	416(%rsp), %r11
	movq	424(%rsp), %r15
	movq	432(%rsp), %rbx
	movq	440(%rsp), %rdi
	movl	448(%rsp), %eax
	movq	464(%rsp), %rdx
	movl	472(%rsp), %r12d
	movzbl	392(%rsp), %esi
	movb	%sil, (%rsp)
	movq	%rcx, %rsi
	imulq	%r10, %rsi
	movss	368(%rsp), %xmm1
	pxor	%xmm0, %xmm0
	comiss	%xmm0, %xmm1
	jbe	.L121
.L2:
	testq	%rdx, %rdx
	setg	%cl
	testb	%al, %cl
	je	.L87
	movq	312(%rsp), %rax
	movl	$0, %ecx
	movzbl	(%rsp), %ebp
	xorl	$1, %ebp
	cmpq	%rax, 456(%rsp)
	jle	.L87
	movq	336(%rsp), %r12
	movq	456(%rsp), %r14
	jmp	.L5
.L121:
	comiss	%xmm0, %xmm9
	ja	.L2
	movl	$0, %eax
.L3:
	cmpq	%rax, %r10
	jle	.L1
	addq	%rsi, %rax
	addq	%rsi, %r10
	movq	408(%rsp), %rcx
	jmp	.L76
.L87:
	testq	%r10, %r10
	jle	.L1
	testb	%r12b, %r12b
	cmove	312(%rsp), %rdx
	movq	%rdx, 56(%rsp)
	cmovne	456(%rsp), %r8
	movq	%r8, 48(%rsp)
	movq	$0, 40(%rsp)
	movl	$0, %eax
	movq	312(%rsp), %r14
	movaps	%xmm9, %xmm10
	movaps	%xmm8, %xmm9
	movaps	%xmm7, %xmm8
.L72:
	cmpq	$0, 40(%rsp)
	movq	56(%rsp), %rcx
	cmove	48(%rsp), %rcx
	movq	%rcx, 24(%rsp)
	leaq	7(%r14), %rdx
	cmpq	%rdx, %rcx
	jle	.L113
	movq	336(%rsp), %rdx
	leaq	(%rdx,%r14,8), %r8
	movq	$-8, %rdx
	subq	%r14, %rdx
	addq	%rcx, %rdx
	andq	$-8, %rdx
	leaq	8(%r14,%rdx), %rbp
	movq	%rbp, 32(%rsp)
	movq	408(%rsp), %r12
	jmp	.L39
	.p2align 6
.L9:
	addq	$1, %rax
	cmpq	%rax, %r14
	jle	.L122
.L5:
	movss	(%r12,%rax,8), %xmm1
	subss	%xmm7, %xmm1
	movss	4(%r12,%rax,8), %xmm0
	subss	%xmm8, %xmm0
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm9
	jb	.L9
	cmpq	%rax, %r9
	setne	%r8b
	orl	%ebp, %r8d
	movzbl	%r8b, %r8d
	addq	%r8, %rcx
	jmp	.L9
.L122:
	cmpq	%r10, %rcx
	cmovg	%r10, %rcx
	movq	%rcx, %r8
	testq	%rcx, %rcx
	jle	.L83
	movl	$0, %ecx
	movl	$0, %eax
	movzbl	(%rsp), %r12d
	xorl	$1, %r12d
	movq	336(%rsp), %rbp
	movq	%r10, 384(%rsp)
	jmp	.L17
.L124:
	movq	408(%rsp), %r10
	movq	%rcx, (%r10,%r14,8)
.L16:
	addq	$1, %rax
.L12:
	addq	$1, %rcx
	cmpq	%rcx, %rdx
	jle	.L115
	cmpq	%r8, %rax
	jge	.L123
.L17:
	movss	0(%rbp,%rcx,8), %xmm0
	subss	%xmm7, %xmm0
	movss	4(%rbp,%rcx,8), %xmm1
	subss	%xmm8, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm9
	jb	.L12
	testb	%r12b, %r12b
	jne	.L90
	cmpq	%rcx, %r9
	je	.L12
.L90:
	leaq	(%rsi,%rax), %r14
	cmpq	%r11, %r14
	jl	.L15
	cmpq	%r15, %r14
	jge	.L15
	movq	%r9, 0(%r13,%r14,8)
.L15:
	cmpq	%rbx, %r14
	jl	.L16
	cmpq	%rdi, %r14
	jl	.L124
	jmp	.L16
.L123:
	movq	384(%rsp), %r10
.L11:
	cmpq	%rax, %r10
	jle	.L1
	movl	$0, %r14d
	movq	312(%rsp), %rcx
	movq	%rcx, 8(%rsp)
	movzbl	(%rsp), %r12d
	xorl	$1, %r12d
	movq	336(%rsp), %rcx
	movq	%rdx, 464(%rsp)
	jmp	.L28
.L83:
	movl	$0, %eax
	jmp	.L11
.L115:
	movq	384(%rsp), %r10
	jmp	.L11
.L84:
	movq	8(%rsp), %rbp
	movl	$0, %edx
	jmp	.L19
.L25:
	addq	$1, %rax
	cmpq	%rax, %r10
	je	.L1
.L21:
	addq	$1, %rdx
	cmpq	%rdx, %rbp
	je	.L125
.L27:
	movss	(%rcx,%rdx,8), %xmm0
	subss	%xmm7, %xmm0
	movss	4(%rcx,%rdx,8), %xmm1
	subss	%xmm8, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm9
	jb	.L21
	testb	%r12b, %r12b
	jne	.L92
	cmpq	%rdx, %r9
	je	.L21
.L92:
	leaq	(%rsi,%rax), %r8
	cmpq	%r11, %r8
	jl	.L24
	cmpq	%r15, %r8
	jge	.L24
	movq	%r9, 0(%r13,%r8,8)
.L24:
	cmpq	%rbx, %r8
	jl	.L25
	cmpq	%rdi, %r8
	jge	.L25
	movq	408(%rsp), %r14
	movq	%rdx, (%r14,%r8,8)
	jmp	.L25
.L125:
	movq	(%rsp), %r14
.L20:
	addq	$1, %r14
	cmpq	$1, %r14
	jg	.L3
	cmpq	%r10, %rax
	jge	.L3
.L28:
	testq	%r14, %r14
	jne	.L84
	movq	456(%rsp), %rdx
	movq	464(%rsp), %rbp
.L19:
	cmpq	%rdx, %rbp
	jle	.L20
	movq	%r14, (%rsp)
	jmp	.L27
.L36:
	addq	$8, %r14
	addq	$64, %r8
	movq	32(%rsp), %rcx
	cmpq	%rcx, %r14
	je	.L126
.L39:
	movss	(%r8), %xmm3
	subss	%xmm8, %xmm3
	movss	4(%r8), %xmm12
	subss	%xmm9, %xmm12
	movss	8(%r8), %xmm4
	subss	%xmm8, %xmm4
	movss	12(%r8), %xmm13
	subss	%xmm9, %xmm13
	movss	16(%r8), %xmm5
	subss	%xmm8, %xmm5
	movss	20(%r8), %xmm14
	subss	%xmm9, %xmm14
	movss	24(%r8), %xmm2
	subss	%xmm8, %xmm2
	movss	28(%r8), %xmm11
	subss	%xmm9, %xmm11
	movss	32(%r8), %xmm1
	subss	%xmm8, %xmm1
	movss	36(%r8), %xmm7
	subss	%xmm9, %xmm7
	movss	40(%r8), %xmm0
	subss	%xmm8, %xmm0
	movss	44(%r8), %xmm6
	subss	%xmm9, %xmm6
	movss	%xmm6, 20(%rsp)
	movss	48(%r8), %xmm6
	subss	%xmm8, %xmm6
	movss	%xmm6, 16(%rsp)
	movss	52(%r8), %xmm6
	subss	%xmm9, %xmm6
	movss	56(%r8), %xmm15
	subss	%xmm8, %xmm15
	movss	%xmm15, 8(%rsp)
	movss	60(%r8), %xmm15
	subss	%xmm9, %xmm15
	mulss	%xmm5, %xmm5
	mulss	%xmm14, %xmm14
	addss	%xmm14, %xmm5
	comiss	%xmm5, %xmm10
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$2, %ecx
	mulss	%xmm4, %xmm4
	mulss	%xmm13, %xmm13
	addss	%xmm13, %xmm4
	comiss	%xmm4, %xmm10
	setnb	%dl
	movzbl	%dl, %edx
	addl	%edx, %edx
	orl	%ecx, %edx
	mulss	%xmm3, %xmm3
	mulss	%xmm12, %xmm12
	addss	%xmm12, %xmm3
	comiss	%xmm3, %xmm10
	setnb	%cl
	movzbl	%cl, %ecx
	orl	%ecx, %edx
	mulss	%xmm2, %xmm2
	mulss	%xmm11, %xmm11
	addss	%xmm11, %xmm2
	comiss	%xmm2, %xmm10
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$3, %ecx
	orl	%ecx, %edx
	mulss	%xmm1, %xmm1
	mulss	%xmm7, %xmm7
	addss	%xmm7, %xmm1
	comiss	%xmm1, %xmm10
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$4, %ecx
	orl	%ecx, %edx
	mulss	%xmm0, %xmm0
	movss	20(%rsp), %xmm1
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm10
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$5, %ecx
	orl	%ecx, %edx
	movss	16(%rsp), %xmm0
	mulss	%xmm0, %xmm0
	mulss	%xmm6, %xmm6
	addss	%xmm0, %xmm6
	comiss	%xmm6, %xmm10
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$6, %ecx
	orl	%ecx, %edx
	movss	8(%rsp), %xmm0
	mulss	%xmm0, %xmm0
	mulss	%xmm15, %xmm15
	addss	%xmm0, %xmm15
	comiss	%xmm15, %xmm10
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$7, %ecx
	orl	%ecx, %edx
	cmpb	$0, (%rsp)
	je	.L32
	movq	%r9, %rcx
	subq	%r14, %rcx
	movq	%rcx, 8(%rsp)
	movl	%r9d, %ebp
	subl	%r14d, %ebp
	movl	%ebp, %ecx
	movl	$-2, %ebp
	roll	%cl, %ebp
	andl	%edx, %ebp
	cmpq	$7, 8(%rsp)
	cmovbe	%ebp, %edx
.L32:
	movq	%r14, %rbp
	testl	%edx, %edx
	jne	.L37
	jmp	.L36
.L126:
	movq	%rcx, %rbp
.L40:
	leaq	3(%rbp), %rdx
	cmpq	%rdx, 24(%rsp)
	jle	.L85
	movq	336(%rsp), %rcx
	leaq	(%rcx,%rbp,8), %rdx
	movzbl	(%rsp), %r14d
	xorl	$1, %r14d
	movq	%r13, 400(%rsp)
	jmp	.L64
.L113:
	movq	%r14, %rbp
	jmp	.L40
.L94:
	leaq	(%rsi,%rax), %r8
	cmpq	%r11, %r8
	jl	.L47
	cmpq	%r15, %r8
	jge	.L47
	movq	400(%rsp), %r13
	movq	%r9, 0(%r13,%r8,8)
.L47:
	cmpq	%rbx, %r8
	jl	.L48
	cmpq	%rdi, %r8
	jge	.L48
	movq	408(%rsp), %r13
	movq	%rbp, 0(%r13,%r8,8)
.L48:
	addq	$1, %rax
	cmpq	%rax, %r10
	je	.L1
.L43:
	comiss	%xmm0, %xmm10
	jb	.L49
	cmpq	%r9, %r12
	jne	.L79
	testb	%r14b, %r14b
	je	.L49
.L79:
	leaq	(%rax,%rsi), %r8
	cmpq	%r11, %r8
	jl	.L52
	cmpq	%r15, %r8
	jge	.L52
	movq	400(%rsp), %r13
	movq	%r9, 0(%r13,%r8,8)
.L52:
	cmpq	%rbx, %r8
	jl	.L53
	cmpq	%rdi, %r8
	jge	.L53
	movq	408(%rsp), %r13
	movq	%r12, 0(%r13,%r8,8)
.L53:
	addq	$1, %rax
	cmpq	%rax, %r10
	je	.L1
.L49:
	subss	%xmm8, %xmm1
	movaps	%xmm1, %xmm0
	subss	%xmm9, %xmm3
	movaps	%xmm3, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm3, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm10
	jb	.L54
	leaq	2(%rcx), %r12
	cmpq	%r9, %r12
	jne	.L97
	testb	%r14b, %r14b
	je	.L54
.L97:
	leaq	(%rax,%rsi), %r8
	cmpq	%r11, %r8
	jl	.L57
	cmpq	%r15, %r8
	jge	.L57
	movq	400(%rsp), %r13
	movq	%r9, 0(%r13,%r8,8)
.L57:
	cmpq	%rbx, %r8
	jl	.L58
	cmpq	%rdi, %r8
	jge	.L58
	movq	408(%rsp), %r13
	movq	%r12, 0(%r13,%r8,8)
.L58:
	addq	$1, %rax
	cmpq	%rax, %r10
	je	.L1
.L54:
	subss	%xmm8, %xmm4
	subss	%xmm9, %xmm5
	mulss	%xmm4, %xmm4
	mulss	%xmm5, %xmm5
	addss	%xmm5, %xmm4
	comiss	%xmm4, %xmm10
	jb	.L59
	addq	$3, %rcx
	cmpq	%rcx, %r9
	jne	.L99
	testb	%r14b, %r14b
	je	.L59
.L99:
	leaq	(%rax,%rsi), %r8
	cmpq	%r11, %r8
	jl	.L62
	cmpq	%r15, %r8
	jge	.L62
	movq	400(%rsp), %r13
	movq	%r9, 0(%r13,%r8,8)
.L62:
	cmpq	%rbx, %r8
	jl	.L63
	cmpq	%rdi, %r8
	jge	.L63
	movq	408(%rsp), %r13
	movq	%rcx, 0(%r13,%r8,8)
.L63:
	addq	$1, %rax
	cmpq	%rax, %r10
	je	.L1
.L59:
	leaq	4(%rbp), %rcx
	addq	$32, %rdx
	addq	$7, %rbp
	cmpq	%rbp, 24(%rsp)
	jle	.L127
	movq	%rcx, %rbp
.L64:
	movq	%rbp, %rcx
	movss	(%rdx), %xmm2
	subss	%xmm8, %xmm2
	movss	4(%rdx), %xmm6
	subss	%xmm9, %xmm6
	leaq	1(%rbp), %r12
	movss	8(%rdx), %xmm0
	subss	%xmm8, %xmm0
	movss	12(%rdx), %xmm1
	subss	%xmm9, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	movss	16(%rdx), %xmm1
	movss	20(%rdx), %xmm3
	movss	24(%rdx), %xmm4
	movss	28(%rdx), %xmm5
	mulss	%xmm2, %xmm2
	mulss	%xmm6, %xmm6
	addss	%xmm6, %xmm2
	comiss	%xmm2, %xmm10
	jb	.L43
	testb	%r14b, %r14b
	jne	.L94
	cmpq	%rbp, %r9
	jne	.L94
	comiss	%xmm0, %xmm10
	jnb	.L79
	jmp	.L49
.L127:
	movq	400(%rsp), %r13
.L42:
	movq	24(%rsp), %rdx
	cmpq	%rcx, %rdx
	jle	.L65
	movzbl	(%rsp), %r8d
	xorl	$1, %r8d
	movq	336(%rsp), %r12
	jmp	.L71
.L85:
	movq	%rbp, %rcx
	jmp	.L42
.L70:
	addq	$1, %rax
	cmpq	%rax, %r10
	je	.L1
.L66:
	addq	$1, %rcx
	cmpq	%rdx, %rcx
	je	.L65
.L71:
	movss	(%r12,%rcx,8), %xmm0
	subss	%xmm8, %xmm0
	movss	4(%r12,%rcx,8), %xmm1
	subss	%xmm9, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm10
	jb	.L66
	testb	%r8b, %r8b
	jne	.L101
	cmpq	%rcx, %r9
	je	.L66
.L101:
	leaq	(%rsi,%rax), %rbp
	cmpq	%r11, %rbp
	jl	.L69
	cmpq	%r15, %rbp
	jge	.L69
	movq	%r9, 0(%r13,%rbp,8)
.L69:
	cmpq	%rbx, %rbp
	jl	.L70
	cmpq	%rdi, %rbp
	jge	.L70
	movq	408(%rsp), %r14
	movq	%rcx, (%r14,%rbp,8)
	jmp	.L70
.L65:
	addq	$1, 40(%rsp)
	movq	40(%rsp), %rcx
	movl	$0, %r14d
	cmpq	$1, %rcx
	jg	.L3
	cmpq	%r10, %rax
	jl	.L72
	jmp	.L3
.L75:
	addq	$1, %rax
	cmpq	%rax, %r10
	je	.L1
.L76:
	movq	%rax, %rdx
	cmpq	%r11, %rax
	jl	.L74
	cmpq	%r15, %rax
	jge	.L74
	movq	$-1, 0(%r13,%rax,8)
.L74:
	cmpq	%rbx, %rdx
	jl	.L75
	cmpq	%rdi, %rdx
	jge	.L75
	movq	$-1, (%rcx,%rax,8)
	jmp	.L75
	.p2align 4
.L33:
	shrl	%edx
	addq	$1, %rbp
.L37:
	testb	$1, %dl
	je	.L33
	leaq	(%rsi,%rax), %rcx
	cmpq	%r11, %rcx
	jl	.L34
	cmpq	%r15, %rcx
	jge	.L34
	movq	%r9, 0(%r13,%rcx,8)
.L34:
	cmpq	%rbx, %rcx
	jl	.L35
	cmpq	%rdi, %rcx
	jge	.L35
	movq	%rbp, (%r12,%rcx,8)
.L35:
	addq	$1, %rax
	cmpq	%rax, %r10
	je	.L1
	shrl	%edx
	je	.L36
	addq	$1, %rbp
	jmp	.L37
.L1:
	movaps	64(%rsp), %xmm6
	movaps	80(%rsp), %xmm7
	movaps	96(%rsp), %xmm8
	movaps	112(%rsp), %xmm9
	movaps	128(%rsp), %xmm10
	movaps	144(%rsp), %xmm11
	movaps	160(%rsp), %xmm12
	movaps	176(%rsp), %xmm13
	movaps	192(%rsp), %xmm14
	movaps	208(%rsp), %xmm15
	addq	$232, %rsp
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
	.globl	probe_new_d2_f32_O1
	.def	probe_new_d2_f32_O1;	.scl	2;	.type	32;	.endef
probe_new_d2_f32_O1:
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
	call	_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb
	addq	$184, %rsp
	.cfi_def_cfa_offset 8
	ret
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
