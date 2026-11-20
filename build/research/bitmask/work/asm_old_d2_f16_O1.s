	.file	"asm_old_d2_f16_O1.cpp"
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
	subq	$120, %rsp
	.cfi_def_cfa_offset 192
	movaps	%xmm6, 64(%rsp)
	movaps	%xmm7, 80(%rsp)
	movaps	%xmm8, 96(%rsp)
	.cfi_offset 23, -128
	.cfi_offset 24, -112
	.cfi_offset 25, -96
	movq	%rcx, %r10
	movq	%rdx, %r9
	movq	%r8, %r11
	movq	224(%rsp), %rcx
	movss	232(%rsp), %xmm3
	movss	240(%rsp), %xmm4
	movss	264(%rsp), %xmm2
	movq	304(%rsp), %r14
	movq	320(%rsp), %rbx
	movl	336(%rsp), %edx
	movl	360(%rsp), %eax
	movzbl	280(%rsp), %edi
	movb	%dil, 38(%rsp)
	movq	%r10, %rdi
	imulq	272(%rsp), %rdi
	movq	%rdi, 8(%rsp)
	movss	256(%rsp), %xmm1
	pxor	%xmm0, %xmm0
	comiss	%xmm0, %xmm1
	jbe	.L218
.L2:
	cmpq	$0, 352(%rsp)
	setg	%r8b
	testb	%dl, %r8b
	je	.L139
	movq	%r9, %r8
	movl	$0, %ebp
	movl	$113, %r12d
	movzbl	38(%rsp), %r13d
	xorl	$1, %r13d
	movq	344(%rsp), %rdx
	cmpq	%r9, 344(%rsp)
	jg	.L5
.L139:
	cmpq	$0, 272(%rsp)
	jle	.L1
	testb	%al, %al
	movq	%r9, %rax
	cmovne	352(%rsp), %rax
	movq	%rax, 24(%rsp)
	cmovne	344(%rsp), %r11
	movl	$0, %r15d
	movl	$0, %eax
	movl	$113, %edi
	movzbl	38(%rsp), %esi
	xorl	$1, %esi
	movb	%sil, 39(%rsp)
	movq	%r11, 40(%rsp)
	movq	%r15, %r11
	movq	%rcx, 224(%rsp)
	movq	%r14, %r15
	movq	8(%rsp), %r14
.L127:
	testq	%r11, %r11
	movq	24(%rsp), %rsi
	cmove	40(%rsp), %rsi
	movq	%rsi, 48(%rsp)
	leaq	3(%r9), %rdx
	cmpq	%rdx, %rsi
	jle	.L196
	movq	224(%rsp), %rcx
	leaq	(%rcx,%r9,4), %r8
	movq	$-4, %rdx
	subq	%r9, %rdx
	addq	%rsi, %rdx
	andq	$-4, %rdx
	leaq	4(%r9,%rdx), %rsi
	movq	%r11, 56(%rsp)
	movq	%rsi, 16(%rsp)
	movzbl	39(%rsp), %esi
	jmp	.L109
.L218:
	comiss	%xmm0, %xmm2
	ja	.L2
	movl	$0, %eax
.L3:
	cmpq	%rax, 272(%rsp)
	jle	.L1
	movq	8(%rsp), %rdi
	addq	%rdi, %rax
	addq	272(%rsp), %rdi
	movq	%rdi, %rcx
	movq	288(%rsp), %r10
	movq	296(%rsp), %r11
	movq	312(%rsp), %r8
	movq	328(%rsp), %r9
	jmp	.L131
.L9:
	cmpl	$31, %r11d
	je	.L219
	addl	$112, %r11d
	sall	$23, %r11d
	sall	$13, %eax
	orl	%edi, %eax
	orl	%eax, %r11d
	movd	%r11d, %xmm0
.L11:
	subss	%xmm3, %xmm0
	movzwl	2(%rcx,%rsi,4), %eax
	movl	%eax, %esi
	sall	$16, %esi
	andl	$-2147483648, %esi
	movl	%eax, %r11d
	shrw	$10, %r11w
	andl	$1023, %eax
	andl	$31, %r11d
	jne	.L13
	movd	%esi, %xmm1
	testl	%eax, %eax
	je	.L15
	.p2align 4
.L14:
	movl	%eax, %edi
	addl	%eax, %eax
	addl	$1, %r11d
	testb	$4, %ah
	je	.L14
	movl	%r12d, %eax
	subl	%r11d, %eax
	sall	$23, %eax
	orl	%esi, %eax
	sall	$14, %edi
	andl	$8380416, %edi
	orl	%edi, %eax
	movd	%eax, %xmm1
	jmp	.L15
.L219:
	sall	$13, %eax
	movl	%eax, %r11d
	orl	%edi, %r11d
	orl	$2139095040, %r11d
	movd	%r11d, %xmm0
	jmp	.L11
.L13:
	cmpl	$31, %r11d
	je	.L220
	addl	$112, %r11d
	sall	$23, %r11d
	sall	$13, %eax
	orl	%esi, %eax
	orl	%eax, %r11d
	movd	%r11d, %xmm1
.L15:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L17
	cmpq	%r8, %r10
	setne	%al
	orl	%r13d, %eax
	movzbl	%al, %eax
	addq	%rax, %rbp
.L17:
	addq	$1, %r8
	cmpq	%r8, %rdx
	jle	.L221
.L5:
	movq	%r8, %rsi
	movzwl	(%rcx,%r8,4), %eax
	movl	%eax, %edi
	sall	$16, %edi
	andl	$-2147483648, %edi
	movl	%eax, %r11d
	shrw	$10, %r11w
	andl	$1023, %eax
	andl	$31, %r11d
	jne	.L9
	movd	%edi, %xmm0
	testl	%eax, %eax
	je	.L11
	.p2align 4
.L10:
	movl	%eax, %r15d
	addl	%eax, %eax
	addl	$1, %r11d
	testb	$4, %ah
	je	.L10
	movl	%r12d, %eax
	subl	%r11d, %eax
	sall	$23, %eax
	movl	%eax, %r11d
	orl	%edi, %r11d
	sall	$14, %r15d
	andl	$8380416, %r15d
	orl	%r15d, %r11d
	movd	%r11d, %xmm0
	jmp	.L11
.L220:
	sall	$13, %eax
	orl	%esi, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm1
	jmp	.L15
.L221:
	cmpq	272(%rsp), %rbp
	cmovg	272(%rsp), %rbp
	movq	%rbp, %r12
	testq	%rbp, %rbp
	jle	.L137
	movl	$0, %r11d
	movl	$0, %eax
	movl	$113, %r15d
	movzbl	38(%rsp), %r13d
	xorl	$1, %r13d
	movq	%r9, 200(%rsp)
	movq	352(%rsp), %rbp
	jmp	.L33
.L20:
	cmpl	$31, %r8d
	je	.L222
	addl	$112, %r8d
	sall	$23, %r8d
	sall	$13, %edx
	orl	%r9d, %edx
	orl	%edx, %r8d
	movd	%r8d, %xmm0
.L22:
	subss	%xmm3, %xmm0
	movzwl	2(%rcx,%rdi,4), %edx
	movl	%edx, %r9d
	sall	$16, %r9d
	andl	$-2147483648, %r9d
	movl	%edx, %r8d
	shrw	$10, %r8w
	andl	$1023, %edx
	andl	$31, %r8d
	jne	.L24
	movd	%r9d, %xmm1
	testl	%edx, %edx
	je	.L26
	.p2align 4
.L25:
	movl	%edx, %esi
	addl	%edx, %edx
	addl	$1, %r8d
	testb	$4, %dh
	je	.L25
	movl	%r15d, %edx
	subl	%r8d, %edx
	sall	$23, %edx
	movl	%edx, %r8d
	orl	%r9d, %r8d
	sall	$14, %esi
	andl	$8380416, %esi
	orl	%esi, %r8d
	movd	%r8d, %xmm1
	jmp	.L26
.L222:
	sall	$13, %edx
	movl	%edx, %r8d
	orl	%r9d, %r8d
	orl	$2139095040, %r8d
	movd	%r8d, %xmm0
	jmp	.L22
.L24:
	cmpl	$31, %r8d
	je	.L223
	addl	$112, %r8d
	sall	$23, %r8d
	sall	$13, %edx
	orl	%r9d, %edx
	orl	%edx, %r8d
	movd	%r8d, %xmm1
.L26:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L28
	testb	%r13b, %r13b
	jne	.L142
	cmpq	%r11, %r10
	jne	.L142
.L28:
	addq	$1, %r11
	cmpq	%r11, %rbp
	jle	.L202
	cmpq	%r12, %rax
	jge	.L224
.L33:
	movq	%r11, %rdi
	movzwl	(%rcx,%r11,4), %edx
	movl	%edx, %r9d
	sall	$16, %r9d
	andl	$-2147483648, %r9d
	movl	%edx, %r8d
	shrw	$10, %r8w
	andl	$1023, %edx
	andl	$31, %r8d
	jne	.L20
	movd	%r9d, %xmm0
	testl	%edx, %edx
	je	.L22
	.p2align 4
.L21:
	movl	%edx, %esi
	addl	%edx, %edx
	addl	$1, %r8d
	testb	$4, %dh
	je	.L21
	movl	%r15d, %edx
	subl	%r8d, %edx
	sall	$23, %edx
	orl	%r9d, %edx
	sall	$14, %esi
	andl	$8380416, %esi
	orl	%esi, %edx
	movd	%edx, %xmm0
	jmp	.L22
.L223:
	sall	$13, %edx
	movl	%edx, %r8d
	orl	%r9d, %r8d
	orl	$2139095040, %r8d
	movd	%r8d, %xmm1
	jmp	.L26
.L142:
	movq	8(%rsp), %rdi
	leaq	(%rax,%rdi), %rdx
	cmpq	%r14, %rdx
	jl	.L31
	cmpq	312(%rsp), %rdx
	jge	.L31
	movq	288(%rsp), %rdi
	movq	%r10, (%rdi,%rdx,8)
.L31:
	cmpq	%rbx, %rdx
	jl	.L32
	cmpq	328(%rsp), %rdx
	jge	.L32
	movq	296(%rsp), %rdi
	movq	%r11, (%rdi,%rdx,8)
.L32:
	addq	$1, %rax
	jmp	.L28
.L224:
	movq	200(%rsp), %r9
.L19:
	cmpq	272(%rsp), %rax
	jge	.L1
	movl	$0, %r13d
	movl	$113, %r15d
	movzbl	38(%rsp), %r12d
	xorl	$1, %r12d
	movq	%r13, %rdi
	movq	272(%rsp), %r13
	movq	%r9, 16(%rsp)
	jmp	.L52
.L137:
	movl	$0, %eax
	jmp	.L19
.L202:
	movq	200(%rsp), %r9
	jmp	.L19
.L138:
	movq	16(%rsp), %rbp
	movl	$0, %r9d
	jmp	.L35
.L37:
	cmpl	$31, %r8d
	je	.L225
	addl	$112, %r8d
	sall	$23, %r8d
	sall	$13, %edx
	orl	%r11d, %edx
	orl	%edx, %r8d
	movd	%r8d, %xmm0
.L39:
	subss	%xmm3, %xmm0
	movzwl	2(%rcx,%rdi,4), %edx
	movl	%edx, %r11d
	sall	$16, %r11d
	andl	$-2147483648, %r11d
	movl	%edx, %r8d
	shrw	$10, %r8w
	andl	$1023, %edx
	andl	$31, %r8d
	jne	.L41
	movd	%r11d, %xmm1
	testl	%edx, %edx
	je	.L43
	.p2align 4
.L42:
	movl	%edx, %esi
	addl	%edx, %edx
	addl	$1, %r8d
	testb	$4, %dh
	je	.L42
	movl	%r15d, %edx
	subl	%r8d, %edx
	sall	$23, %edx
	orl	%r11d, %edx
	sall	$14, %esi
	andl	$8380416, %esi
	orl	%esi, %edx
	movd	%edx, %xmm1
	jmp	.L43
.L225:
	sall	$13, %edx
	orl	%r11d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm0
	jmp	.L39
.L41:
	cmpl	$31, %r8d
	je	.L226
	addl	$112, %r8d
	sall	$23, %r8d
	sall	$13, %edx
	orl	%r11d, %edx
	orl	%edx, %r8d
	movd	%r8d, %xmm1
.L43:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L45
	testb	%r12b, %r12b
	jne	.L144
	cmpq	%r9, %r10
	jne	.L144
.L45:
	addq	$1, %r9
	cmpq	%r9, %rbp
	je	.L227
.L51:
	movq	%r9, %rdi
	movzwl	(%rcx,%r9,4), %edx
	movl	%edx, %r11d
	sall	$16, %r11d
	andl	$-2147483648, %r11d
	movl	%edx, %r8d
	shrw	$10, %r8w
	andl	$1023, %edx
	andl	$31, %r8d
	jne	.L37
	movd	%r11d, %xmm0
	testl	%edx, %edx
	je	.L39
	.p2align 4
.L38:
	movl	%edx, %esi
	addl	%edx, %edx
	addl	$1, %r8d
	testb	$4, %dh
	je	.L38
	movl	%r15d, %edx
	subl	%r8d, %edx
	sall	$23, %edx
	orl	%r11d, %edx
	sall	$14, %esi
	andl	$8380416, %esi
	orl	%esi, %edx
	movd	%edx, %xmm0
	jmp	.L39
.L226:
	sall	$13, %edx
	orl	%r11d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm1
	jmp	.L43
.L144:
	movq	8(%rsp), %rdi
	leaq	(%rax,%rdi), %rdx
	cmpq	%r14, %rdx
	jl	.L48
	cmpq	312(%rsp), %rdx
	jge	.L48
	movq	288(%rsp), %rdi
	movq	%r10, (%rdi,%rdx,8)
.L48:
	cmpq	%rbx, %rdx
	jl	.L49
	cmpq	328(%rsp), %rdx
	jge	.L49
	movq	296(%rsp), %rdi
	movq	%r9, (%rdi,%rdx,8)
.L49:
	addq	$1, %rax
	cmpq	%rax, %r13
	jne	.L45
.L1:
	movaps	64(%rsp), %xmm6
	movaps	80(%rsp), %xmm7
	movaps	96(%rsp), %xmm8
	addq	$120, %rsp
	.cfi_remember_state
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
.L227:
	.cfi_restore_state
	movq	(%rsp), %rdi
.L36:
	addq	$1, %rdi
	cmpq	$1, %rdi
	jg	.L3
	cmpq	%r13, %rax
	jge	.L3
.L52:
	testq	%rdi, %rdi
	jne	.L138
	movq	344(%rsp), %r9
	movq	352(%rsp), %rbp
.L35:
	cmpq	%r9, %rbp
	jle	.L36
	movq	%rdi, (%rsp)
	jmp	.L51
.L56:
	cmpl	$31, %ebp
	je	.L228
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm0
.L58:
	subss	%xmm3, %xmm0
	movzwl	2(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L60
	movd	%r12d, %xmm1
	testl	%edx, %edx
	je	.L62
	.p2align 4
.L61:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L61
	movl	%edi, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %edx
	movd	%edx, %xmm1
	jmp	.L62
.L228:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm0
	jmp	.L58
.L60:
	cmpl	$31, %ebp
	je	.L229
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm1
.L62:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	leaq	1(%r11), %rdx
	movq	%rdx, (%rsp)
	movzwl	4(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L64
	movd	%r12d, %xmm1
	testl	%edx, %edx
	je	.L66
	.p2align 4
.L65:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L65
	movl	%edi, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %edx
	movd	%edx, %xmm1
	jmp	.L66
.L229:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm1
	jmp	.L62
.L64:
	cmpl	$31, %ebp
	je	.L230
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm1
.L66:
	subss	%xmm3, %xmm1
	movzwl	6(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L68
	movd	%r12d, %xmm5
	testl	%edx, %edx
	je	.L70
	.p2align 4
.L69:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L69
	movl	%edi, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %edx
	movd	%edx, %xmm5
	jmp	.L70
.L230:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm1
	jmp	.L66
.L68:
	cmpl	$31, %ebp
	je	.L231
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm5
.L70:
	subss	%xmm4, %xmm5
	mulss	%xmm1, %xmm1
	mulss	%xmm5, %xmm5
	addss	%xmm5, %xmm1
	movzwl	8(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L72
	movd	%r12d, %xmm6
	testl	%edx, %edx
	je	.L74
	.p2align 4
.L73:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L73
	movl	%edi, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %edx
	movd	%edx, %xmm6
	jmp	.L74
.L231:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm5
	jmp	.L70
.L72:
	cmpl	$31, %ebp
	je	.L232
	addl	$112, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm6
.L74:
	movzwl	10(%rcx), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %r13d
	shrw	$10, %r13w
	andl	$1023, %edx
	movl	%r13d, %ebp
	andl	$31, %ebp
	jne	.L76
	movd	%r12d, %xmm5
	testl	%edx, %edx
	je	.L78
	.p2align 4
.L77:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L77
	movl	%edi, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%edx, %r12d
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %r12d
	movd	%r12d, %xmm5
	jmp	.L78
.L232:
	sall	$13, %edx
	orl	%r12d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm6
	jmp	.L74
.L76:
	cmpl	$31, %ebp
	je	.L233
	leal	112(%rbp), %r13d
	movl	%r13d, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%edx, %r12d
	orl	%r12d, %ebp
	movd	%ebp, %xmm5
.L78:
	movzwl	12(%rcx), %edx
	movl	%edx, %r13d
	sall	$16, %r13d
	andl	$-2147483648, %r13d
	movl	%r13d, %r12d
	movl	%edx, %r13d
	shrw	$10, %r13w
	andl	$1023, %edx
	movl	%r13d, %ebp
	andl	$31, %ebp
	jne	.L80
	movd	%r12d, %xmm8
	testl	%edx, %edx
	je	.L82
	.p2align 4
.L81:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L81
	movl	%edi, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %edx
	movd	%edx, %xmm8
	jmp	.L82
.L233:
	sall	$13, %edx
	movl	%edx, %r13d
	orl	%r12d, %r13d
	orl	$2139095040, %r13d
	movd	%r13d, %xmm5
	jmp	.L78
.L80:
	cmpl	$31, %ebp
	je	.L234
	leal	112(%rbp), %r13d
	movl	%r13d, %ebp
	sall	$23, %ebp
	sall	$13, %edx
	orl	%r12d, %edx
	orl	%edx, %ebp
	movd	%ebp, %xmm8
.L82:
	movzwl	14(%rcx), %ecx
	movl	%ecx, %r12d
	sall	$16, %r12d
	movl	%r12d, %r13d
	andl	$-2147483648, %r13d
	movl	%ecx, %r12d
	shrw	$10, %r12w
	andl	$1023, %ecx
	andl	$31, %r12d
	jne	.L84
	movd	%r13d, %xmm7
	testl	%ecx, %ecx
	je	.L86
	.p2align 4
.L85:
	movl	%ecx, %edx
	addl	%ecx, %ecx
	addl	$1, %r12d
	testb	$4, %ch
	je	.L85
	movl	%edi, %ecx
	subl	%r12d, %ecx
	sall	$23, %ecx
	orl	%r13d, %ecx
	sall	$14, %edx
	andl	$8380416, %edx
	orl	%edx, %ecx
	movd	%ecx, %xmm7
	jmp	.L86
.L234:
	sall	$13, %edx
	orl	%edx, %r12d
	orl	$2139095040, %r12d
	movd	%r12d, %xmm8
	jmp	.L82
.L84:
	cmpl	$31, %r12d
	je	.L235
	addl	$112, %r12d
	sall	$23, %r12d
	sall	$13, %ecx
	orl	%r13d, %ecx
	orl	%ecx, %r12d
	movd	%r12d, %xmm7
.L86:
	comiss	%xmm0, %xmm2
	jb	.L88
	testb	%sil, %sil
	jne	.L146
	cmpq	%r9, %r10
	jne	.L146
	comiss	%xmm1, %xmm2
	jb	.L94
	jmp	.L134
.L235:
	sall	$13, %ecx
	orl	%r13d, %ecx
	orl	$2139095040, %ecx
	movd	%ecx, %xmm7
	jmp	.L86
.L146:
	leaq	(%r14,%rax), %rdx
	cmpq	%r15, %rdx
	jl	.L92
	cmpq	312(%rsp), %rdx
	jge	.L92
	movq	288(%rsp), %rcx
	movq	%r10, (%rcx,%rdx,8)
.L92:
	cmpq	%rbx, %rdx
	jl	.L93
	cmpq	328(%rsp), %rdx
	jge	.L93
	movq	296(%rsp), %rcx
	movq	%r9, (%rcx,%rdx,8)
.L93:
	addq	$1, %rax
	cmpq	%rax, 272(%rsp)
	je	.L1
.L88:
	comiss	%xmm1, %xmm2
	jb	.L94
	testb	%sil, %sil
	jne	.L134
	cmpq	%r10, (%rsp)
	je	.L94
.L134:
	leaq	(%rax,%r14), %r13
	cmpq	%r15, %r13
	jl	.L97
	cmpq	312(%rsp), %r13
	jge	.L97
	movq	288(%rsp), %rcx
	movq	%r10, (%rcx,%r13,8)
.L97:
	cmpq	%rbx, %r13
	jl	.L98
	cmpq	328(%rsp), %r13
	jge	.L98
	movq	296(%rsp), %rcx
	movq	(%rsp), %rdx
	movq	%rdx, (%rcx,%r13,8)
.L98:
	addq	$1, %rax
	cmpq	%rax, 272(%rsp)
	je	.L1
.L94:
	subss	%xmm3, %xmm6
	movaps	%xmm6, %xmm0
	subss	%xmm4, %xmm5
	movaps	%xmm5, %xmm1
	mulss	%xmm6, %xmm0
	mulss	%xmm5, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L99
	leaq	2(%r11), %rdx
	testb	%sil, %sil
	jne	.L149
	cmpq	%r10, %rdx
	je	.L99
.L149:
	leaq	(%rax,%r14), %r13
	cmpq	%r15, %r13
	jl	.L102
	cmpq	312(%rsp), %r13
	jge	.L102
	movq	288(%rsp), %rcx
	movq	%r10, (%rcx,%r13,8)
.L102:
	cmpq	%rbx, %r13
	jl	.L103
	cmpq	328(%rsp), %r13
	jge	.L103
	movq	296(%rsp), %rcx
	movq	%rdx, (%rcx,%r13,8)
.L103:
	addq	$1, %rax
	cmpq	%rax, 272(%rsp)
	je	.L1
.L99:
	movaps	%xmm8, %xmm0
	subss	%xmm3, %xmm0
	subss	%xmm4, %xmm7
	movaps	%xmm7, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm7, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L104
	addq	$3, %r11
	testb	%sil, %sil
	jne	.L151
	cmpq	%r11, %r10
	je	.L104
.L151:
	leaq	(%rax,%r14), %rdx
	cmpq	%r15, %rdx
	jl	.L107
	cmpq	312(%rsp), %rdx
	jge	.L107
	movq	288(%rsp), %rcx
	movq	%r10, (%rcx,%rdx,8)
.L107:
	cmpq	%rbx, %rdx
	jl	.L108
	cmpq	328(%rsp), %rdx
	jge	.L108
	movq	296(%rsp), %rcx
	movq	%r11, (%rcx,%rdx,8)
.L108:
	addq	$1, %rax
	cmpq	%rax, 272(%rsp)
	je	.L1
.L104:
	addq	$4, %r9
	addq	$16, %r8
	movq	16(%rsp), %rcx
	cmpq	%rcx, %r9
	je	.L236
.L109:
	movq	%r9, %r11
	movq	%r8, %rcx
	movzwl	(%r8), %edx
	movl	%edx, %r12d
	sall	$16, %r12d
	andl	$-2147483648, %r12d
	movl	%edx, %ebp
	shrw	$10, %bp
	andl	$1023, %edx
	andl	$31, %ebp
	jne	.L56
	movd	%r12d, %xmm0
	testl	%edx, %edx
	je	.L58
	.p2align 4
.L57:
	movl	%edx, %r13d
	addl	%edx, %edx
	addl	$1, %ebp
	testb	$4, %dh
	je	.L57
	movl	%edi, %edx
	subl	%ebp, %edx
	sall	$23, %edx
	orl	%r12d, %edx
	sall	$14, %r13d
	andl	$8380416, %r13d
	orl	%r13d, %edx
	movd	%edx, %xmm0
	jmp	.L58
.L236:
	movq	56(%rsp), %r11
	movq	%rcx, %rsi
.L110:
	movq	48(%rsp), %rcx
	cmpq	%rsi, %rcx
	jle	.L112
	movl	$113, %r13d
	movzbl	38(%rsp), %r12d
	xorl	$1, %r12d
	movq	%r14, (%rsp)
	movq	%r11, 16(%rsp)
	movq	%rcx, %r14
	movq	224(%rsp), %r11
	jmp	.L126
.L196:
	movq	%r9, %rsi
	jmp	.L110
.L113:
	cmpl	$31, %ecx
	je	.L237
	addl	$112, %ecx
	sall	$23, %ecx
	sall	$13, %edx
	orl	%r8d, %edx
	orl	%edx, %ecx
	movd	%ecx, %xmm0
.L115:
	subss	%xmm3, %xmm0
	movzwl	2(%r11,%rbp,4), %edx
	movl	%edx, %r8d
	sall	$16, %r8d
	andl	$-2147483648, %r8d
	movl	%edx, %ecx
	shrw	$10, %cx
	andl	$1023, %edx
	andl	$31, %ecx
	jne	.L117
	movd	%r8d, %xmm1
	testl	%edx, %edx
	je	.L119
	.p2align 4
.L118:
	movl	%edx, %r9d
	addl	%edx, %edx
	addl	$1, %ecx
	testb	$4, %dh
	je	.L118
	movl	%r13d, %edx
	subl	%ecx, %edx
	sall	$23, %edx
	orl	%r8d, %edx
	sall	$14, %r9d
	andl	$8380416, %r9d
	orl	%r9d, %edx
	movd	%edx, %xmm1
	jmp	.L119
.L237:
	sall	$13, %edx
	orl	%r8d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm0
	jmp	.L115
.L117:
	cmpl	$31, %ecx
	je	.L238
	addl	$112, %ecx
	sall	$23, %ecx
	sall	$13, %edx
	orl	%r8d, %edx
	orl	%edx, %ecx
	movd	%ecx, %xmm1
.L119:
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L121
	testb	%r12b, %r12b
	jne	.L153
	cmpq	%rsi, %r10
	jne	.L153
.L121:
	addq	$1, %rsi
	cmpq	%r14, %rsi
	je	.L239
.L126:
	movq	%rsi, %rbp
	movzwl	(%r11,%rsi,4), %edx
	movl	%edx, %r8d
	sall	$16, %r8d
	andl	$-2147483648, %r8d
	movl	%edx, %ecx
	shrw	$10, %cx
	andl	$1023, %edx
	andl	$31, %ecx
	jne	.L113
	movd	%r8d, %xmm0
	testl	%edx, %edx
	je	.L115
	.p2align 4
.L114:
	movl	%edx, %r9d
	addl	%edx, %edx
	addl	$1, %ecx
	testb	$4, %dh
	je	.L114
	movl	%r13d, %edx
	subl	%ecx, %edx
	sall	$23, %edx
	orl	%r8d, %edx
	sall	$14, %r9d
	andl	$8380416, %r9d
	orl	%r9d, %edx
	movd	%edx, %xmm0
	jmp	.L115
.L238:
	sall	$13, %edx
	orl	%r8d, %edx
	orl	$2139095040, %edx
	movd	%edx, %xmm1
	jmp	.L119
.L153:
	movq	(%rsp), %rcx
	leaq	(%rcx,%rax), %rdx
	cmpq	%r15, %rdx
	jl	.L124
	cmpq	312(%rsp), %rdx
	jge	.L124
	movq	288(%rsp), %rcx
	movq	%r10, (%rcx,%rdx,8)
.L124:
	cmpq	%rbx, %rdx
	jl	.L125
	cmpq	328(%rsp), %rdx
	jge	.L125
	movq	296(%rsp), %rcx
	movq	%rsi, (%rcx,%rdx,8)
.L125:
	addq	$1, %rax
	cmpq	%rax, 272(%rsp)
	jne	.L121
	jmp	.L1
.L239:
	movq	(%rsp), %r14
	movq	16(%rsp), %r11
.L112:
	addq	$1, %r11
	movl	$0, %r9d
	cmpq	$1, %r11
	jg	.L216
	cmpq	272(%rsp), %rax
	jl	.L127
	movq	%r15, %r14
	jmp	.L3
.L240:
	movq	$-1, (%r11,%rax,8)
.L130:
	addq	$1, %rax
	cmpq	%rax, %rcx
	je	.L1
.L131:
	movq	%rax, %rdx
	cmpq	%rax, %r14
	jg	.L129
	cmpq	%rax, %r8
	jle	.L129
	movq	$-1, (%r10,%rax,8)
.L129:
	cmpq	%rdx, %rbx
	jg	.L130
	cmpq	%rdx, %r9
	jg	.L240
	jmp	.L130
.L216:
	movq	%r15, %r14
	jmp	.L3
	.cfi_endproc
.LFE1108:
	.text
	.globl	probe_old_d2_f16_O1
	.def	probe_old_d2_f16_O1;	.scl	2;	.type	32;	.endef
probe_old_d2_f16_O1:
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
