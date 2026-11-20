	.file	"asm_new_d2_f16_O1.cpp"
	.text
	.section	.text$_Z15RadiusScanQueryILi2ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb,"x"
	.linkonce discard
	.globl	_Z15RadiusScanQueryILi2ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb
	.def	_Z15RadiusScanQueryILi2ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb;	.scl	2;	.type	32;	.endef
_Z15RadiusScanQueryILi2ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb:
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
	subq	$168, %rsp
	.cfi_def_cfa_offset 240
	movaps	%xmm6, 64(%rsp)
	movaps	%xmm7, 80(%rsp)
	movaps	%xmm8, 96(%rsp)
	movaps	%xmm9, 112(%rsp)
	movaps	%xmm10, 128(%rsp)
	movaps	%xmm11, 144(%rsp)
	.cfi_offset 23, -176
	.cfi_offset 24, -160
	.cfi_offset 25, -144
	.cfi_offset 26, -128
	.cfi_offset 27, -112
	.cfi_offset 28, -96
	movq	%rcx, %r9
	movq	%rdx, %r12
	movq	%r8, %r10
	movq	272(%rsp), %rdx
	movss	280(%rsp), %xmm3
	movss	288(%rsp), %xmm4
	movss	312(%rsp), %xmm2
	movq	352(%rsp), %r14
	movq	368(%rsp), %r15
	movl	384(%rsp), %ecx
	movl	408(%rsp), %eax
	movzbl	328(%rsp), %edi
	movb	%dil, 8(%rsp)
	movq	%r9, %rdi
	imulq	320(%rsp), %rdi
	movq	%rdi, (%rsp)
	movss	304(%rsp), %xmm1
	pxor	%xmm0, %xmm0
	comiss	%xmm0, %xmm1
	jbe	.L345
.L2:
	cmpq	$0, 400(%rsp)
	setg	%r8b
	testb	%cl, %r8b
	je	.L215
	movq	%r12, %r8
	movl	$0, %esi
	movl	$113, %edi
	movzbl	8(%rsp), %ebp
	xorl	$1, %ebp
	movq	392(%rsp), %rcx
	cmpq	%r12, 392(%rsp)
	jg	.L5
.L215:
	cmpq	$0, 320(%rsp)
	jle	.L1
	testb	%al, %al
	movq	%r12, %rax
	cmovne	400(%rsp), %rax
	movq	%rax, 40(%rsp)
	cmovne	392(%rsp), %r10
	movq	$0, 32(%rsp)
	movl	$0, %eax
	movq	%r10, 48(%rsp)
	movq	(%rsp), %r10
	movq	%rdx, 272(%rsp)
	movq	320(%rsp), %r8
	movq	360(%rsp), %r11
	movq	376(%rsp), %rbx
.L200:
	cmpq	$0, 32(%rsp)
	movq	40(%rsp), %rdi
	cmove	48(%rsp), %rdi
	movq	%rdi, 16(%rsp)
	leaq	7(%r12), %rdx
	cmpq	%rdx, %rdi
	jle	.L305
	movq	272(%rsp), %rsi
	leaq	(%rsi,%r12,4), %r13
	movq	$-8, %rdx
	subq	%r12, %rdx
	addq	%rdi, %rdx
	andq	$-8, %rdx
	leaq	8(%r12,%rdx), %rsi
	movq	%rsi, 24(%rsp)
	jmp	.L127
.L345:
	comiss	%xmm0, %xmm2
	ja	.L2
	movl	$0, %eax
.L3:
	cmpq	%rax, 320(%rsp)
	jle	.L1
	movq	(%rsp), %rdi
	addq	%rdi, %rax
	addq	320(%rsp), %rdi
	movq	%rdi, %rcx
	movq	336(%rsp), %r10
	movq	344(%rsp), %r11
	movq	360(%rsp), %r8
	movq	376(%rsp), %r9
	jmp	.L204
.L9:
	cmpl	$31, %r10d
	je	.L346
	addl	$112, %r10d
	sall	$23, %r10d
	sall	$13, %eax
	orl	%ebx, %eax
	orl	%eax, %r10d
	movd	%r10d, %xmm0
.L11:
	subss	%xmm3, %xmm0
	movzwl	2(%rdx,%r11,4), %eax
	movl	%eax, %r11d
	sall	$16, %r11d
	andl	$-2147483648, %r11d
	movl	%eax, %r10d
	shrw	$10, %r10w
	andl	$1023, %eax
	andl	$31, %r10d
	jne	.L13
	movd	%r11d, %xmm1
	testl	%eax, %eax
	je	.L15
	.p2align 4
.L14:
	movl	%eax, %ebx
	addl	%eax, %eax
	addl	$1, %r10d
	testb	$4, %ah
	je	.L14
	movl	%edi, %eax
	subl	%r10d, %eax
	sall	$23, %eax
	orl	%r11d, %eax
	sall	$14, %ebx
	andl	$8380416, %ebx
	orl	%ebx, %eax
	movd	%eax, %xmm1
	jmp	.L15
.L346:
	sall	$13, %eax
	movl	%eax, %r10d
	orl	%ebx, %r10d
	orl	$2139095040, %r10d
	movd	%r10d, %xmm0
	jmp	.L11
.L13:
	cmpl	$31, %r10d
	je	.L347
	addl	$112, %r10d
	sall	$23, %r10d
	sall	$13, %eax
	orl	%r11d, %eax
	orl	%eax, %r10d
	movd	%r10d, %xmm1
.L15:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L17
	cmpq	%r8, %r9
	setne	%al
	orl	%ebp, %eax
	movzbl	%al, %eax
	addq	%rax, %rsi
.L17:
	addq	$1, %r8
	cmpq	%r8, %rcx
	jle	.L348
.L5:
	movq	%r8, %r11
	movzwl	(%rdx,%r8,4), %eax
	movl	%eax, %ebx
	sall	$16, %ebx
	andl	$-2147483648, %ebx
	movl	%eax, %r10d
	shrw	$10, %r10w
	andl	$1023, %eax
	andl	$31, %r10d
	jne	.L9
	movd	%ebx, %xmm0
	testl	%eax, %eax
	je	.L11
	.p2align 4
.L10:
	movl	%eax, %r13d
	addl	%eax, %eax
	addl	$1, %r10d
	testb	$4, %ah
	je	.L10
	movl	%edi, %eax
	subl	%r10d, %eax
	sall	$23, %eax
	movl	%eax, %r10d
	orl	%ebx, %r10d
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %r10d
	movd	%r10d, %xmm0
	jmp	.L11
.L347:
	sall	$13, %eax
	orl	%r11d, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm1
	jmp	.L15
.L348:
	cmpq	320(%rsp), %rsi
	movq	%rsi, %rdi
	cmovg	320(%rsp), %rdi
	testq	%rdi, %rdi
	jle	.L211
	movl	$0, %r10d
	movl	$0, %eax
	movl	$113, %r13d
	movzbl	8(%rsp), %ebp
	xorl	$1, %ebp
	movq	%r12, 248(%rsp)
	movq	400(%rsp), %r12
	jmp	.L33
.L20:
	cmpl	$31, %r8d
	je	.L349
	addl	$112, %r8d
	sall	$23, %r8d
	sall	$13, %ecx
	orl	%r11d, %ecx
	orl	%ecx, %r8d
	movd	%r8d, %xmm0
.L22:
	subss	%xmm3, %xmm0
	movzwl	2(%rdx,%rsi,4), %ecx
	movl	%ecx, %r11d
	sall	$16, %r11d
	andl	$-2147483648, %r11d
	movl	%ecx, %r8d
	shrw	$10, %r8w
	andl	$1023, %ecx
	andl	$31, %r8d
	jne	.L24
	movd	%r11d, %xmm1
	testl	%ecx, %ecx
	je	.L26
	.p2align 4
.L25:
	movl	%ecx, %ebx
	addl	%ecx, %ecx
	addl	$1, %r8d
	testb	$4, %ch
	je	.L25
	movl	%r13d, %ecx
	subl	%r8d, %ecx
	sall	$23, %ecx
	orl	%r11d, %ecx
	sall	$14, %ebx
	andl	$8380416, %ebx
	orl	%ebx, %ecx
	movd	%ecx, %xmm1
	jmp	.L26
.L349:
	sall	$13, %ecx
	orl	%r11d, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L22
.L24:
	cmpl	$31, %r8d
	je	.L350
	addl	$112, %r8d
	sall	$23, %r8d
	sall	$13, %ecx
	orl	%r11d, %ecx
	orl	%ecx, %r8d
	movd	%r8d, %xmm1
.L26:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L28
	testb	%bpl, %bpl
	jne	.L218
	cmpq	%r10, %r9
	jne	.L218
.L28:
	addq	$1, %r10
	cmpq	%r10, %r12
	jle	.L311
	cmpq	%rdi, %rax
	jge	.L351
.L33:
	movq	%r10, %rsi
	movzwl	(%rdx,%r10,4), %ecx
	movl	%ecx, %r11d
	sall	$16, %r11d
	andl	$-2147483648, %r11d
	movl	%ecx, %r8d
	shrw	$10, %r8w
	andl	$1023, %ecx
	andl	$31, %r8d
	jne	.L20
	movd	%r11d, %xmm0
	testl	%ecx, %ecx
	je	.L22
	.p2align 4
.L21:
	movl	%ecx, %ebx
	addl	%ecx, %ecx
	addl	$1, %r8d
	testb	$4, %ch
	je	.L21
	movl	%r13d, %ecx
	subl	%r8d, %ecx
	sall	$23, %ecx
	orl	%r11d, %ecx
	sall	$14, %ebx
	andl	$8380416, %ebx
	orl	%ebx, %ecx
	movd	%ecx, %xmm0
	jmp	.L22
.L350:
	sall	$13, %ecx
	movl	%ecx, %r8d
	orl	%r11d, %r8d
	orl	$2139095040, %r8d
	movd	%r8d, %xmm1
	jmp	.L26
.L218:
	movq	(%rsp), %rbx
	leaq	(%rbx,%rax), %rcx
	cmpq	%r14, %rcx
	jl	.L31
	cmpq	360(%rsp), %rcx
	jge	.L31
	movq	336(%rsp), %rbx
	movq	%r9, (%rbx,%rcx,8)
.L31:
	cmpq	376(%rsp), %rcx
	jge	.L32
	cmpq	%r15, %rcx
	jl	.L32
	movq	344(%rsp), %rbx
	movq	%r10, (%rbx,%rcx,8)
.L32:
	addq	$1, %rax
	jmp	.L28
.L351:
	movq	248(%rsp), %r12
.L19:
	cmpq	%rax, 320(%rsp)
	jle	.L1
	movl	$0, %r13d
	movq	%r12, %r11
	movl	$113, %r12d
	movzbl	8(%rsp), %ebp
	xorl	$1, %ebp
	movq	%r13, %rsi
	movq	320(%rsp), %r13
	movq	%r11, 16(%rsp)
	jmp	.L52
.L211:
	movl	$0, %eax
	jmp	.L19
.L311:
	movq	248(%rsp), %r12
	jmp	.L19
.L212:
	movq	16(%rsp), %rdi
	movl	$0, %r10d
	jmp	.L35
.L37:
	cmpl	$31, %r8d
	je	.L352
	addl	$112, %r8d
	sall	$23, %r8d
	sall	$13, %ecx
	orl	%r11d, %ecx
	orl	%ecx, %r8d
	movd	%r8d, %xmm0
.L39:
	subss	%xmm3, %xmm0
	movzwl	2(%rdx,%rsi,4), %ecx
	movl	%ecx, %r11d
	sall	$16, %r11d
	andl	$-2147483648, %r11d
	movl	%ecx, %r8d
	shrw	$10, %r8w
	andl	$1023, %ecx
	andl	$31, %r8d
	jne	.L41
	movd	%r11d, %xmm1
	testl	%ecx, %ecx
	je	.L43
	.p2align 4
.L42:
	movl	%ecx, %ebx
	addl	%ecx, %ecx
	addl	$1, %r8d
	testb	$4, %ch
	je	.L42
	movl	%r12d, %ecx
	subl	%r8d, %ecx
	sall	$23, %ecx
	orl	%r11d, %ecx
	sall	$14, %ebx
	andl	$8380416, %ebx
	orl	%ebx, %ecx
	movd	%ecx, %xmm1
	jmp	.L43
.L352:
	sall	$13, %ecx
	orl	%r11d, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L39
.L41:
	cmpl	$31, %r8d
	je	.L353
	addl	$112, %r8d
	sall	$23, %r8d
	sall	$13, %ecx
	orl	%r11d, %ecx
	orl	%ecx, %r8d
	movd	%r8d, %xmm1
.L43:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L45
	testb	%bpl, %bpl
	jne	.L220
	cmpq	%r10, %r9
	jne	.L220
.L45:
	addq	$1, %r10
	cmpq	%r10, %rdi
	je	.L354
.L51:
	movq	%r10, %rsi
	movzwl	(%rdx,%r10,4), %ecx
	movl	%ecx, %r11d
	sall	$16, %r11d
	andl	$-2147483648, %r11d
	movl	%ecx, %r8d
	shrw	$10, %r8w
	andl	$1023, %ecx
	andl	$31, %r8d
	jne	.L37
	movd	%r11d, %xmm0
	testl	%ecx, %ecx
	je	.L39
	.p2align 4
.L38:
	movl	%ecx, %ebx
	addl	%ecx, %ecx
	addl	$1, %r8d
	testb	$4, %ch
	je	.L38
	movl	%r12d, %ecx
	subl	%r8d, %ecx
	sall	$23, %ecx
	orl	%r11d, %ecx
	sall	$14, %ebx
	andl	$8380416, %ebx
	orl	%ebx, %ecx
	movd	%ecx, %xmm0
	jmp	.L39
.L353:
	sall	$13, %ecx
	orl	%r11d, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm1
	jmp	.L43
.L220:
	movq	(%rsp), %rsi
	leaq	(%rsi,%rax), %rcx
	cmpq	%r14, %rcx
	jl	.L48
	cmpq	360(%rsp), %rcx
	jge	.L48
	movq	336(%rsp), %rsi
	movq	%r9, (%rsi,%rcx,8)
.L48:
	cmpq	%r15, %rcx
	jl	.L49
	cmpq	376(%rsp), %rcx
	jge	.L49
	movq	344(%rsp), %rsi
	movq	%r10, (%rsi,%rcx,8)
.L49:
	addq	$1, %rax
	cmpq	%rax, %r13
	jne	.L45
.L1:
	movaps	64(%rsp), %xmm6
	movaps	80(%rsp), %xmm7
	movaps	96(%rsp), %xmm8
	movaps	112(%rsp), %xmm9
	movaps	128(%rsp), %xmm10
	movaps	144(%rsp), %xmm11
	addq	$168, %rsp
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
.L354:
	.cfi_restore_state
	movq	8(%rsp), %rsi
.L36:
	addq	$1, %rsi
	cmpq	$1, %rsi
	jg	.L3
	cmpq	%r13, %rax
	jge	.L3
.L52:
	testq	%rsi, %rsi
	jne	.L212
	movq	392(%rsp), %r10
	movq	400(%rsp), %rdi
.L35:
	cmpq	%r10, %rdi
	jle	.L36
	movq	%rsi, 8(%rsp)
	jmp	.L51
.L56:
	cmpl	$31, %esi
	je	.L355
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm9
.L58:
	subss	%xmm3, %xmm9
	movzwl	2(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L60
	movd	%edi, %xmm0
	testl	%ecx, %ecx
	je	.L62
	.p2align 4
.L61:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L61
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm0
	jmp	.L62
.L355:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm9
	jmp	.L58
.L60:
	cmpl	$31, %esi
	je	.L356
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm0
.L62:
	subss	%xmm4, %xmm0
	mulss	%xmm9, %xmm9
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm9
	movzwl	4(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L64
	movd	%edi, %xmm10
	testl	%ecx, %ecx
	je	.L66
	.p2align 4
.L65:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L65
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm10
	jmp	.L66
.L356:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L62
.L64:
	cmpl	$31, %esi
	je	.L357
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm10
.L66:
	subss	%xmm3, %xmm10
	movzwl	6(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L68
	movd	%edi, %xmm0
	testl	%ecx, %ecx
	je	.L70
	.p2align 4
.L69:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L69
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm0
	jmp	.L70
.L357:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm10
	jmp	.L66
.L68:
	cmpl	$31, %esi
	je	.L358
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm0
.L70:
	subss	%xmm4, %xmm0
	mulss	%xmm10, %xmm10
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm10
	movzwl	8(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L72
	movd	%edi, %xmm8
	testl	%ecx, %ecx
	je	.L74
	.p2align 4
.L73:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L73
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm8
	jmp	.L74
.L358:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L70
.L72:
	cmpl	$31, %esi
	je	.L359
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm8
.L74:
	subss	%xmm3, %xmm8
	movzwl	10(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L76
	movd	%edi, %xmm0
	testl	%ecx, %ecx
	je	.L78
	.p2align 4
.L77:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L77
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm0
	jmp	.L78
.L359:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm8
	jmp	.L74
.L76:
	cmpl	$31, %esi
	je	.L360
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm0
.L78:
	subss	%xmm4, %xmm0
	mulss	%xmm8, %xmm8
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm8
	movzwl	12(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L80
	movd	%edi, %xmm7
	testl	%ecx, %ecx
	je	.L82
	.p2align 4
.L81:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L81
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm7
	jmp	.L82
.L360:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L78
.L80:
	cmpl	$31, %esi
	je	.L361
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm7
.L82:
	subss	%xmm3, %xmm7
	movzwl	14(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L84
	movd	%edi, %xmm0
	testl	%ecx, %ecx
	je	.L86
	.p2align 4
.L85:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L85
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm0
	jmp	.L86
.L361:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm7
	jmp	.L82
.L84:
	cmpl	$31, %esi
	je	.L362
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm0
.L86:
	subss	%xmm4, %xmm0
	mulss	%xmm7, %xmm7
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm7
	movzwl	16(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L88
	movd	%edi, %xmm6
	testl	%ecx, %ecx
	je	.L90
	.p2align 4
.L89:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L89
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm6
	jmp	.L90
.L362:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L86
.L88:
	cmpl	$31, %esi
	je	.L363
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm6
.L90:
	subss	%xmm3, %xmm6
	movzwl	18(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L92
	movd	%edi, %xmm0
	testl	%ecx, %ecx
	je	.L94
	.p2align 4
.L93:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L93
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm0
	jmp	.L94
.L363:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm6
	jmp	.L90
.L92:
	cmpl	$31, %esi
	je	.L364
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm0
.L94:
	subss	%xmm4, %xmm0
	mulss	%xmm6, %xmm6
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm6
	movzwl	20(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L96
	movd	%edi, %xmm5
	testl	%ecx, %ecx
	je	.L98
	.p2align 4
.L97:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L97
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm5
	jmp	.L98
.L364:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L94
.L96:
	cmpl	$31, %esi
	je	.L365
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm5
.L98:
	subss	%xmm3, %xmm5
	movzwl	22(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L100
	movd	%edi, %xmm0
	testl	%ecx, %ecx
	je	.L102
	.p2align 4
.L101:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L101
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm0
	jmp	.L102
.L365:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm5
	jmp	.L98
.L100:
	cmpl	$31, %esi
	je	.L366
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm0
.L102:
	subss	%xmm4, %xmm0
	mulss	%xmm5, %xmm5
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm5
	movzwl	24(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L104
	movd	%edi, %xmm0
	testl	%ecx, %ecx
	je	.L106
	.p2align 4
.L105:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L105
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm0
	jmp	.L106
.L366:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L102
.L104:
	cmpl	$31, %esi
	je	.L367
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm0
.L106:
	subss	%xmm3, %xmm0
	movzwl	26(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L108
	movd	%edi, %xmm1
	testl	%ecx, %ecx
	je	.L110
	.p2align 4
.L109:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L109
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm1
	jmp	.L110
.L367:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L106
.L108:
	cmpl	$31, %esi
	je	.L368
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm1
.L110:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movzwl	28(%rdx), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L112
	movd	%edi, %xmm0
	testl	%ecx, %ecx
	je	.L114
	.p2align 4
.L113:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L113
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm0
	jmp	.L114
.L368:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm1
	jmp	.L110
.L112:
	cmpl	$31, %esi
	je	.L369
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	%ecx, %esi
	movd	%esi, %xmm0
.L114:
	subss	%xmm3, %xmm0
	movzwl	30(%rdx), %edx
	movl	%edx, %esi
	sall	$16, %esi
	andl	$-2147483648, %esi
	movl	%edx, %ecx
	shrw	$10, %cx
	andl	$1023, %edx
	andl	$31, %ecx
	jne	.L116
	movd	%esi, %xmm11
	testl	%edx, %edx
	je	.L118
	.p2align 4
.L117:
	movl	%edx, %edi
	addl	%edx, %edx
	addl	$1, %ecx
	testb	$4, %dh
	je	.L117
	movl	$113, %edx
	subl	%ecx, %edx
	sall	$23, %edx
	orl	%esi, %edx
	sall	$14, %edi
	andl	$8380416, %edi
	orl	%edi, %edx
	movd	%edx, %xmm11
	jmp	.L118
.L369:
	sall	$13, %ecx
	orl	%edi, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm0
	jmp	.L114
.L116:
	cmpl	$31, %ecx
	je	.L370
	addl	$112, %ecx
	sall	$23, %ecx
	sall	$13, %edx
	orl	%esi, %edx
	orl	%edx, %ecx
	movd	%ecx, %xmm11
.L118:
	subss	%xmm4, %xmm11
	comiss	%xmm10, %xmm2
	setnb	%dl
	movzbl	%dl, %edx
	addl	%edx, %edx
	comiss	%xmm9, %xmm2
	setnb	%cl
	movzbl	%cl, %ecx
	orl	%ecx, %edx
	comiss	%xmm8, %xmm2
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$2, %ecx
	orl	%ecx, %edx
	comiss	%xmm7, %xmm2
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$3, %ecx
	orl	%ecx, %edx
	comiss	%xmm6, %xmm2
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$4, %ecx
	orl	%ecx, %edx
	comiss	%xmm5, %xmm2
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$5, %ecx
	orl	%ecx, %edx
	comiss	%xmm1, %xmm2
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$6, %ecx
	orl	%ecx, %edx
	mulss	%xmm0, %xmm0
	mulss	%xmm11, %xmm11
	addss	%xmm11, %xmm0
	comiss	%xmm0, %xmm2
	setnb	%cl
	movzbl	%cl, %ecx
	sall	$7, %ecx
	orl	%ecx, %edx
	cmpb	$0, 8(%rsp)
	je	.L120
	movq	%r9, %rdi
	subq	%r12, %rdi
	movl	%r9d, %ecx
	subl	%r12d, %ecx
	movl	$-2, %esi
	roll	%cl, %esi
	andl	%edx, %esi
	cmpq	$7, %rdi
	cmovbe	%esi, %edx
.L120:
	movq	%r12, %rsi
	testl	%edx, %edx
	jne	.L125
.L124:
	addq	$8, %r12
	addq	$32, %r13
	movq	24(%rsp), %rdi
	cmpq	%rdi, %r12
	je	.L371
.L127:
	movq	%r13, %rdx
	movzwl	0(%r13), %ecx
	movl	%ecx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%ecx, %esi
	shrw	$10, %si
	andl	$1023, %ecx
	andl	$31, %esi
	jne	.L56
	movd	%edi, %xmm9
	testl	%ecx, %ecx
	je	.L58
	.p2align 4
.L57:
	movl	%ecx, %ebp
	addl	%ecx, %ecx
	addl	$1, %esi
	testb	$4, %ch
	je	.L57
	movl	$113, %ecx
	subl	%esi, %ecx
	sall	$23, %ecx
	orl	%edi, %ecx
	sall	$14, %ebp
	movl	%ebp, %esi
	andl	$8380416, %esi
	orl	%esi, %ecx
	movd	%ecx, %xmm9
	jmp	.L58
.L370:
	sall	$13, %edx
	orl	%esi, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm11
	jmp	.L118
.L371:
	movq	%rdi, %rsi
.L128:
	leaq	3(%rsi), %rdx
	cmpq	%rdx, 16(%rsp)
	jle	.L213
	movq	272(%rsp), %rdi
	leaq	(%rdi,%rsi,4), %rdi
	movzbl	8(%rsp), %edx
	xorl	$1, %edx
	movq	%r8, 320(%rsp)
	movq	%r11, 360(%rsp)
	movq	%rbx, 376(%rsp)
	movl	%edx, %ebx
	jmp	.L184
.L305:
	movq	%r12, %rsi
	jmp	.L128
.L131:
	cmpl	$31, %ebp
	je	.L372
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm0
.L133:
	subss	%xmm3, %xmm0
	movzwl	2(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L135
	movd	%r12d, %xmm1
	testl	%edx, %edx
	je	.L137
	.p2align 4
.L136:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L136
	movl	$113, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	movl	%r13d, %ebp
	andl	$8380416, %ebp
	orl	%ebp, %edx
	movd	%edx, %xmm1
	jmp	.L137
.L372:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm0
	jmp	.L133
.L135:
	cmpl	$31, %ebp
	je	.L373
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm1
.L137:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	movaps	%xmm0, %xmm5
	addss	%xmm1, %xmm5
	leaq	1(%r11), %r8
	movzwl	4(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L139
	movd	%r12d, %xmm0
	testl	%edx, %edx
	je	.L141
	.p2align 4
.L140:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L140
	movl	$113, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	movl	%r13d, %ebp
	andl	$8380416, %ebp
	orl	%ebp, %edx
	movd	%edx, %xmm0
	jmp	.L141
.L373:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm1
	jmp	.L137
.L139:
	cmpl	$31, %ebp
	je	.L374
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm0
.L141:
	subss	%xmm3, %xmm0
	movzwl	6(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L143
	movd	%r12d, %xmm1
	testl	%edx, %edx
	je	.L145
	.p2align 4
.L144:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L144
	movl	$113, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	movl	%r13d, %ebp
	andl	$8380416, %ebp
	orl	%ebp, %edx
	movd	%edx, %xmm1
	jmp	.L145
.L374:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm0
	jmp	.L141
.L143:
	cmpl	$31, %ebp
	je	.L375
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm1
.L145:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	movaps	%xmm0, %xmm6
	addss	%xmm1, %xmm6
	movzwl	8(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L147
	movd	%r12d, %xmm1
	testl	%edx, %edx
	je	.L149
	.p2align 4
.L148:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L148
	movl	$113, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	movl	%r13d, %ebp
	andl	$8380416, %ebp
	orl	%ebp, %edx
	movd	%edx, %xmm1
	jmp	.L149
.L375:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm1
	jmp	.L145
.L147:
	cmpl	$31, %ebp
	je	.L376
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm1
.L149:
	movzwl	10(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %r13d
	shrw	$10, %r13w
	andl	$1023, %edx
	movl	%r13d, %ebp
	andl	$31, %ebp
	jne	.L151
	movd	%r12d, %xmm7
	testl	%edx, %edx
	je	.L153
	.p2align 4
.L152:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L152
	movl	$113, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%edx, %r12d
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %r12d
	movd	%r12d, %xmm7
	jmp	.L153
.L376:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm1
	jmp	.L149
.L151:
	cmpl	$31, %ebp
	je	.L377
	leal	112(%rbp), %r13d
	movl	%r13d, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%edx, %r12d
	orl	%r12d, %ebp
	movd	%ebp, %xmm7
.L153:
	movzwl	12(%rcx), %edx
	movl	%edx, %r13d
	sall	$16, %r13d
	movl	%r13d, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %r13d
	shrw	$10, %r13w
	andl	$1023, %edx
	movl	%r13d, %ebp
	andl	$31, %ebp
	jne	.L155
	movd	%r12d, %xmm0
	testl	%edx, %edx
	je	.L157
	.p2align 4
.L156:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L156
	movl	$113, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%edx, %r12d
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %r12d
	movd	%r12d, %xmm0
	jmp	.L157
.L377:
	sall	$13, %edx
	movl	%edx, %r13d
	orl	%r12d, %r13d
	orl	$2139095040, %r13d
	movd	%r13d, %xmm7
	jmp	.L153
.L155:
	cmpl	$31, %ebp
	je	.L378
	leal	112(%rbp), %r13d
	movl	%r13d, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm0
.L157:
	movzwl	14(%rcx), %ecx
	movl	%ecx, %r13d
	sall	$16, %r13d
	andl	$-2147483648, %r13d
	movl	%ecx, %r12d
	shrw	$10, %r12w
	andl	$1023, %ecx
	andl	$31, %r12d
	jne	.L159
	movd	%r13d, %xmm8
	testl	%ecx, %ecx
	je	.L161
	.p2align 4
.L160:
	movl	%ecx, %edx
	addl	%ecx, %ecx
	addl	$1, %r12d
	testb	$4, %ch
	je	.L160
	movl	$113, %ecx
	subl	%r12d, %ecx
	sall	$23, %ecx
	orl	%r13d, %ecx
	sall	$14, %edx
	andl	$8380416, %edx
	orl	%edx, %ecx
	movd	%ecx, %xmm8
	jmp	.L161
.L378:
	sall	$13, %edx
	orl	%edx, %r12d
	orl	$2139095040, %r12d
	movd	%r12d, %xmm0
	jmp	.L157
.L159:
	cmpl	$31, %r12d
	je	.L379
	addl	$112, %r12d
	sall	$23, %r12d
	sall	$13, %ecx
	orl	%r13d, %ecx
	orl	%ecx, %r12d
	movd	%r12d, %xmm8
.L161:
	comiss	%xmm5, %xmm2
	jb	.L163
	testb	%bl, %bl
	jne	.L222
	cmpq	%rsi, %r9
	jne	.L222
	comiss	%xmm6, %xmm2
	jnb	.L207
	jmp	.L169
.L379:
	sall	$13, %ecx
	orl	%r13d, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm8
	jmp	.L161
.L222:
	leaq	(%r10,%rax), %r13
	cmpq	%r14, %r13
	jl	.L167
	cmpq	360(%rsp), %r13
	jge	.L167
	movq	336(%rsp), %rdx
	movq	%r9, (%rdx,%r13,8)
.L167:
	cmpq	%r15, %r13
	jl	.L168
	cmpq	376(%rsp), %r13
	jge	.L168
	movq	344(%rsp), %rdx
	movq	%rsi, (%rdx,%r13,8)
.L168:
	addq	$1, %rax
	cmpq	%rax, 320(%rsp)
	je	.L1
.L163:
	comiss	%xmm6, %xmm2
	jb	.L169
	testb	%bl, %bl
	jne	.L207
	cmpq	%r9, %r8
	je	.L169
.L207:
	leaq	(%rax,%r10), %r13
	cmpq	%r14, %r13
	jl	.L172
	cmpq	360(%rsp), %r13
	jge	.L172
	movq	336(%rsp), %rdx
	movq	%r9, (%rdx,%r13,8)
.L172:
	cmpq	%r15, %r13
	jl	.L173
	cmpq	376(%rsp), %r13
	jge	.L173
	movq	344(%rsp), %rdx
	movq	%r8, (%rdx,%r13,8)
.L173:
	addq	$1, %rax
	cmpq	%rax, 320(%rsp)
	je	.L1
.L169:
	subss	%xmm3, %xmm1
	subss	%xmm4, %xmm7
	movaps	%xmm7, %xmm5
	mulss	%xmm1, %xmm1
	mulss	%xmm7, %xmm5
	addss	%xmm5, %xmm1
	comiss	%xmm1, %xmm2
	jb	.L174
	leaq	2(%r11), %r13
	testb	%bl, %bl
	jne	.L225
	cmpq	%r9, %r13
	je	.L174
.L225:
	leaq	(%rax,%r10), %rdx
	cmpq	%r14, %rdx
	jl	.L177
	cmpq	360(%rsp), %rdx
	jge	.L177
	movq	336(%rsp), %rcx
	movq	%r9, (%rcx,%rdx,8)
.L177:
	cmpq	%r15, %rdx
	jl	.L178
	cmpq	376(%rsp), %rdx
	jge	.L178
	movq	344(%rsp), %rcx
	movq	%r13, (%rcx,%rdx,8)
.L178:
	addq	$1, %rax
	cmpq	%rax, 320(%rsp)
	je	.L1
.L174:
	subss	%xmm3, %xmm0
	movaps	%xmm8, %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L179
	addq	$3, %r11
	testb	%bl, %bl
	jne	.L227
	cmpq	%r11, %r9
	je	.L179
.L227:
	leaq	(%rax,%r10), %rdx
	cmpq	%r14, %rdx
	jl	.L182
	cmpq	360(%rsp), %rdx
	jge	.L182
	movq	336(%rsp), %rcx
	movq	%r9, (%rcx,%rdx,8)
.L182:
	cmpq	%r15, %rdx
	jl	.L183
	cmpq	376(%rsp), %rdx
	jge	.L183
	movq	344(%rsp), %rcx
	movq	%r11, (%rcx,%rdx,8)
.L183:
	addq	$1, %rax
	cmpq	%rax, 320(%rsp)
	je	.L1
.L179:
	leaq	4(%rsi), %r12
	addq	$16, %rdi
	addq	$7, %rsi
	cmpq	%rsi, 16(%rsp)
	jle	.L380
	movq	%r12, %rsi
.L184:
	movq	%rsi, %r11
	movq	%rdi, %rcx
	movzwl	(%rdi), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L131
	movd	%r12d, %xmm0
	testl	%edx, %edx
	je	.L133
	.p2align 4
.L132:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L132
	movl	$113, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	movl	%r13d, %ebp
	andl	$8380416, %ebp
	orl	%ebp, %edx
	movd	%edx, %xmm0
	jmp	.L133
.L380:
	movq	320(%rsp), %r8
	movq	360(%rsp), %r11
	movq	376(%rsp), %rbx
.L130:
	movq	16(%rsp), %rdi
	cmpq	%rdi, %r12
	jge	.L185
	movl	$113, %r13d
	movzbl	8(%rsp), %edi
	xorl	$1, %edi
	movb	%dil, 63(%rsp)
	movq	272(%rsp), %rcx
	jmp	.L199
.L213:
	movq	%rsi, %r12
	jmp	.L130
.L186:
	cmpl	$31, %esi
	je	.L381
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %edx
	orl	%edi, %edx
	orl	%edx, %esi
	movd	%esi, %xmm0
.L188:
	subss	%xmm3, %xmm0
	movzwl	2(%rcx,%rbp,4), %edx
	movl	%edx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%edx, %esi
	shrw	$10, %si
	andl	$1023, %edx
	andl	$31, %esi
	jne	.L190
	movd	%edi, %xmm1
	testl	%edx, %edx
	je	.L192
.L191:
	movl	%edx, %ebp
	addl	%edx, %edx
	addl	$1, %esi
	testb	$4, %dh
	je	.L191
	movl	%r13d, %edx
	subl	%esi, %edx
	sall	$23, %edx
	orl	%edi, %edx
	movl	%ebp, %esi
	sall	$14, %esi
	andl	$8380416, %esi
	orl	%esi, %edx
	movd	%edx, %xmm1
	jmp	.L192
.L381:
	sall	$13, %edx
	orl	%edi, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm0
	jmp	.L188
.L190:
	cmpl	$31, %esi
	je	.L382
	addl	$112, %esi
	sall	$23, %esi
	sall	$13, %edx
	orl	%edi, %edx
	orl	%edx, %esi
	movd	%esi, %xmm1
.L192:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L194
	cmpb	$0, 63(%rsp)
	jne	.L229
	cmpq	%r9, %r12
	jne	.L229
.L194:
	addq	$1, %r12
	movq	16(%rsp), %rdi
	cmpq	%rdi, %r12
	je	.L185
.L199:
	movq	%r12, %rbp
	movzwl	(%rcx,%r12,4), %edx
	movl	%edx, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%edx, %esi
	shrw	$10, %si
	andl	$1023, %edx
	andl	$31, %esi
	jne	.L186
	movd	%edi, %xmm0
	testl	%edx, %edx
	je	.L188
.L187:
	movl	%edx, 24(%rsp)
	addl	%edx, %edx
	addl	$1, %esi
	testb	$4, %dh
	je	.L187
	movl	%r13d, %edx
	subl	%esi, %edx
	sall	$23, %edx
	orl	%edi, %edx
	movl	24(%rsp), %esi
	sall	$14, %esi
	andl	$8380416, %esi
	orl	%esi, %edx
	movd	%edx, %xmm0
	jmp	.L188
.L382:
	sall	$13, %edx
	orl	%edi, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm1
	jmp	.L192
.L229:
	leaq	(%r10,%rax), %rdx
	cmpq	%r14, %rdx
	jl	.L197
	cmpq	%r11, %rdx
	jge	.L197
	movq	336(%rsp), %rdi
	movq	%r9, (%rdi,%rdx,8)
.L197:
	cmpq	%r15, %rdx
	jl	.L198
	cmpq	%rbx, %rdx
	jge	.L198
	movq	344(%rsp), %rdi
	movq	%r12, (%rdi,%rdx,8)
.L198:
	addq	$1, %rax
	cmpq	%rax, %r8
	jne	.L194
	jmp	.L1
.L185:
	addq	$1, 32(%rsp)
	movq	32(%rsp), %rdi
	movl	$0, %r12d
	cmpq	$1, %rdi
	jg	.L3
	cmpq	%r8, %rax
	jl	.L200
	jmp	.L3
.L203:
	addq	$1, %rax
	cmpq	%rax, %rcx
	je	.L1
.L204:
	movq	%rax, %rdx
	cmpq	%rax, %r14
	jg	.L202
	cmpq	%rax, %r8
	jle	.L202
	movq	$-1, (%r10,%rax,8)
.L202:
	cmpq	%rdx, %r15
	jg	.L203
	cmpq	%rdx, %r9
	jle	.L203
	movq	$-1, (%r11,%rax,8)
	jmp	.L203
	.p2align 4
.L121:
	shrl	%edx
	addq	$1, %rsi
.L125:
	testb	$1, %dl
	je	.L121
	leaq	(%r10,%rax), %rcx
	cmpq	%r14, %rcx
	jl	.L122
	cmpq	%r11, %rcx
	jge	.L122
	movq	336(%rsp), %rdi
	movq	%r9, (%rdi,%rcx,8)
.L122:
	cmpq	%r15, %rcx
	jl	.L123
	cmpq	%rbx, %rcx
	jge	.L123
	movq	344(%rsp), %rdi
	movq	%rsi, (%rdi,%rcx,8)
.L123:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
	shrl	%edx
	je	.L124
	addq	$1, %rsi
	jmp	.L125
	.cfi_endproc
.LFE1108:
	.text
	.globl	probe_new_d2_f16_O1
	.def	probe_new_d2_f16_O1;	.scl	2;	.type	32;	.endef
probe_new_d2_f16_O1:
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
	call	_Z15RadiusScanQueryILi2ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb
	addq	$184, %rsp
	.cfi_def_cfa_offset 8
	ret
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
