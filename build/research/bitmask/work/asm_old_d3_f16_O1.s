	.file	"asm_old_d3_f16_O1.cpp"
	.text
	.section	.text$_Z11RadiusDist2ILi3ELb1EEfPhxfff,"x"
	.linkonce discard
	.globl	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	.def	_Z11RadiusDist2ILi3ELb1EEfPhxfff;	.scl	2;	.type	32;	.endef
_Z11RadiusDist2ILi3ELb1EEfPhxfff:
.LFB1147:
	.cfi_startproc
	leaq	(%rdx,%rdx,2), %rax
	leaq	(%rcx,%rax,2), %rdx
	movzwl	(%rdx), %eax
	movl	%eax, %ecx
	sall	$16, %ecx
	andl	$-2147483648, %ecx
	movl	%ecx, %r8d
	movl	%eax, %ecx
	shrw	$10, %cx
	andl	$1023, %eax
	andl	$31, %ecx
	jne	.L2
	movd	%r8d, %xmm1
	testl	%eax, %eax
	je	.L4
	.p2align 4
.L3:
	movl	%eax, %r9d
	addl	%eax, %eax
	addl	$1, %ecx
	testb	$4, %ah
	je	.L3
	movl	$113, %eax
	subl	%ecx, %eax
	sall	$23, %eax
	orl	%r8d, %eax
	sall	$14, %r9d
	andl	$8380416, %r9d
	orl	%r9d, %eax
	movd	%eax, %xmm1
	jmp	.L4
.L2:
	cmpl	$31, %ecx
	je	.L20
	addl	$112, %ecx
	sall	$23, %ecx
	sall	$13, %eax
	orl	%r8d, %eax
	orl	%eax, %ecx
	movd	%ecx, %xmm1
.L4:
	subss	%xmm2, %xmm1
	movzwl	2(%rdx), %eax
	movl	%eax, %ecx
	sall	$16, %ecx
	andl	$-2147483648, %ecx
	movl	%ecx, %r8d
	movl	%eax, %ecx
	shrw	$10, %cx
	andl	$1023, %eax
	andl	$31, %ecx
	jne	.L6
	movd	%r8d, %xmm0
	testl	%eax, %eax
	je	.L8
	.p2align 4
.L7:
	movl	%eax, %r9d
	addl	%eax, %eax
	addl	$1, %ecx
	testb	$4, %ah
	je	.L7
	movl	$113, %eax
	subl	%ecx, %eax
	sall	$23, %eax
	orl	%r8d, %eax
	sall	$14, %r9d
	andl	$8380416, %r9d
	orl	%r9d, %eax
	movd	%eax, %xmm0
	jmp	.L8
.L20:
	sall	$13, %eax
	orl	%r8d, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm1
	jmp	.L4
.L6:
	cmpl	$31, %ecx
	je	.L21
	sall	$13, %eax
	orl	%r8d, %eax
	addl	$112, %ecx
	sall	$23, %ecx
	orl	%ecx, %eax
	movd	%eax, %xmm0
.L8:
	subss	%xmm3, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm1
	movzwl	4(%rdx), %eax
	movl	%eax, %edx
	sall	$16, %edx
	andl	$-2147483648, %edx
	movl	%edx, %ecx
	movl	%eax, %edx
	shrw	$10, %dx
	andl	$1023, %eax
	andl	$31, %edx
	jne	.L10
	movd	%ecx, %xmm0
	testl	%eax, %eax
	je	.L12
	.p2align 4
.L11:
	movl	%eax, %r8d
	addl	%eax, %eax
	addl	$1, %edx
	testb	$4, %ah
	je	.L11
	movl	$113, %eax
	subl	%edx, %eax
	sall	$23, %eax
	orl	%ecx, %eax
	sall	$14, %r8d
	andl	$8380416, %r8d
	orl	%r8d, %eax
	movd	%eax, %xmm0
	jmp	.L12
.L21:
	sall	$13, %eax
	orl	%r8d, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm0
	jmp	.L8
.L10:
	cmpl	$31, %edx
	je	.L22
	sall	$13, %eax
	orl	%ecx, %eax
	addl	$112, %edx
	sall	$23, %edx
	orl	%edx, %eax
	movd	%eax, %xmm0
.L12:
	subss	40(%rsp), %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	ret
.L22:
	sall	$13, %eax
	orl	%ecx, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm0
	jmp	.L12
	.cfi_endproc
.LFE1147:
	.section	.text$_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb,"x"
	.linkonce discard
	.globl	_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb
	.def	_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb;	.scl	2;	.type	32;	.endef
_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb:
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
	movaps	%xmm6, 128(%rsp)
	movaps	%xmm7, 144(%rsp)
	movaps	%xmm8, 160(%rsp)
	movaps	%xmm9, 176(%rsp)
	movaps	%xmm10, 192(%rsp)
	movaps	%xmm11, 208(%rsp)
	.cfi_offset 23, -176
	.cfi_offset 24, -160
	.cfi_offset 25, -144
	.cfi_offset 26, -128
	.cfi_offset 27, -112
	.cfi_offset 28, -96
	movq	%rcx, %r15
	movq	%rdx, %rsi
	movq	%r8, %r9
	movss	344(%rsp), %xmm7
	movss	352(%rsp), %xmm8
	movss	360(%rsp), %xmm9
	movss	376(%rsp), %xmm6
	movq	416(%rsp), %r13
	movq	432(%rsp), %r14
	movl	448(%rsp), %edx
	movl	472(%rsp), %eax
	movzbl	392(%rsp), %r10d
	imulq	384(%rsp), %rcx
	movss	368(%rsp), %xmm1
	pxor	%xmm0, %xmm0
	comiss	%xmm0, %xmm1
	jbe	.L170
.L24:
	cmpq	$0, 464(%rsp)
	setg	%r8b
	testb	%dl, %r8b
	je	.L121
	movq	%rsi, %rbx
	movl	$0, %ebp
	movl	%r10d, %edi
	xorl	$1, %edi
	cmpq	%rsi, 456(%rsp)
	jle	.L121
	movq	%rcx, 56(%rsp)
	movq	%rsi, 312(%rsp)
	movq	336(%rsp), %rsi
	movb	%r10b, 64(%rsp)
	movl	%edi, %r12d
	movq	456(%rsp), %rdi
	jmp	.L27
.L170:
	comiss	%xmm0, %xmm6
	ja	.L24
	movl	$0, %ebx
.L25:
	cmpq	%rbx, 384(%rsp)
	jle	.L23
	addq	%rcx, %rbx
	addq	384(%rsp), %rcx
	movq	%rcx, %rdx
	movq	400(%rsp), %r9
	movq	408(%rsp), %r10
	movq	424(%rsp), %rcx
	movq	440(%rsp), %r8
	jmp	.L113
.L121:
	cmpq	$0, 384(%rsp)
	jle	.L23
	testb	%al, %al
	movq	%rsi, %rax
	cmovne	464(%rsp), %rax
	movq	%rax, 96(%rsp)
	cmovne	456(%rsp), %r9
	movq	%r9, 88(%rsp)
	movq	$0, 80(%rsp)
	movl	$0, %ebx
	movq	336(%rsp), %rax
	leaq	18(%rax), %r12
	movl	%r10d, %eax
	xorl	$1, %eax
	movb	%al, 126(%rsp)
	movq	%rcx, 56(%rsp)
	movq	336(%rsp), %rbp
	movb	%r10b, 127(%rsp)
	movq	%r13, 416(%rsp)
	movq	%r15, %r13
	movq	%r14, 432(%rsp)
	movq	%r12, 104(%rsp)
.L109:
	cmpq	$0, 80(%rsp)
	movq	96(%rsp), %r14
	cmove	88(%rsp), %r14
	leaq	3(%rsi), %rax
	cmpq	%rax, %r14
	jle	.L158
	leaq	(%rsi,%rsi,2), %rax
	movq	104(%rsp), %rdi
	leaq	(%rdi,%rax,2), %rdi
	movq	%r14, %rax
	subq	%rsi, %rax
	leaq	-4(%rax), %rax
	andq	$-4, %rax
	leaq	4(%rsi,%rax), %r15
	movq	%r14, 112(%rsp)
	movq	%r15, 72(%rsp)
	movzbl	126(%rsp), %r15d
	jmp	.L99
.L31:
	addq	$1, %rbx
	cmpq	%rbx, %rdi
	jle	.L171
.L27:
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rbx, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm6
	jb	.L31
	cmpq	%rbx, %r15
	setne	%al
	orl	%r12d, %eax
	movzbl	%al, %eax
	addq	%rax, %rbp
	jmp	.L31
.L171:
	movq	56(%rsp), %rcx
	movq	312(%rsp), %rsi
	movzbl	64(%rsp), %r10d
	cmpq	384(%rsp), %rbp
	cmovg	384(%rsp), %rbp
	testq	%rbp, %rbp
	jle	.L119
	movl	$0, %edi
	movl	$0, %ebx
	movl	%r10d, %r12d
	xorl	$1, %r12d
	movq	336(%rsp), %rsi
	movq	%r13, 416(%rsp)
	movq	464(%rsp), %r13
	jmp	.L39
.L173:
	movq	408(%rsp), %rcx
	movq	%rdi, (%rcx,%rax,8)
.L38:
	addq	$1, %rbx
.L34:
	addq	$1, %rdi
	cmpq	%rdi, %r13
	jle	.L160
	cmpq	%rbp, %rbx
	jge	.L172
.L39:
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rdi, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm6
	jb	.L34
	testb	%r12b, %r12b
	jne	.L124
	cmpq	%rdi, %r15
	je	.L34
.L124:
	movq	56(%rsp), %rax
	addq	%rbx, %rax
	cmpq	416(%rsp), %rax
	jl	.L37
	cmpq	424(%rsp), %rax
	jge	.L37
	movq	400(%rsp), %rcx
	movq	%r15, (%rcx,%rax,8)
.L37:
	cmpq	%r14, %rax
	jl	.L38
	cmpq	440(%rsp), %rax
	jl	.L173
	jmp	.L38
.L172:
	movq	56(%rsp), %rcx
	movq	312(%rsp), %rsi
	movzbl	64(%rsp), %r10d
	movq	416(%rsp), %r13
.L33:
	cmpq	%rbx, 384(%rsp)
	jle	.L23
	movl	$0, %r9d
	movl	$113, %edi
	xorl	$1, %r10d
	movl	%r10d, %ebp
	movq	%rcx, 56(%rsp)
	movq	%r9, %r12
	movq	384(%rsp), %rcx
	movq	%rsi, 72(%rsp)
	jmp	.L62
.L119:
	movl	$0, %ebx
	jmp	.L33
.L160:
	movq	56(%rsp), %rcx
	movq	312(%rsp), %rsi
	movzbl	64(%rsp), %r10d
	movq	416(%rsp), %r13
	jmp	.L33
.L120:
	movq	72(%rsp), %r11
	movl	$0, %r9d
	jmp	.L41
.L43:
	cmpl	$31, %edx
	je	.L174
	addl	$112, %edx
	sall	$23, %edx
	sall	$13, %eax
	orl	%esi, %eax
	orl	%eax, %edx
	movd	%edx, %xmm0
.L45:
	subss	%xmm7, %xmm0
	movzwl	2(%r10), %eax
	movl	%eax, %esi
	sall	$16, %esi
	andl	$-2147483648, %esi
	movl	%eax, %edx
	shrw	$10, %dx
	andl	$1023, %eax
	andl	$31, %edx
	jne	.L47
	movd	%esi, %xmm1
	testl	%eax, %eax
	je	.L49
	.p2align 4
.L48:
	movl	%eax, %r12d
	addl	%eax, %eax
	addl	$1, %edx
	testb	$4, %ah
	je	.L48
	movl	%edi, %eax
	subl	%edx, %eax
	sall	$23, %eax
	orl	%esi, %eax
	sall	$14, %r12d
	andl	$8380416, %r12d
	orl	%r12d, %eax
	movd	%eax, %xmm1
	jmp	.L49
.L174:
	sall	$13, %eax
	orl	%esi, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm0
	jmp	.L45
.L47:
	cmpl	$31, %edx
	je	.L175
	addl	$112, %edx
	sall	$23, %edx
	sall	$13, %eax
	orl	%esi, %eax
	orl	%eax, %edx
	movd	%edx, %xmm1
.L49:
	subss	%xmm8, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movzwl	4(%r10), %eax
	movl	%eax, %r10d
	sall	$16, %r10d
	andl	$-2147483648, %r10d
	movl	%eax, %edx
	shrw	$10, %dx
	andl	$1023, %eax
	andl	$31, %edx
	jne	.L51
	movd	%r10d, %xmm0
	testl	%eax, %eax
	je	.L53
	.p2align 4
.L52:
	movl	%eax, %esi
	addl	%eax, %eax
	addl	$1, %edx
	testb	$4, %ah
	je	.L52
	movl	%edi, %eax
	subl	%edx, %eax
	sall	$23, %eax
	orl	%r10d, %eax
	sall	$14, %esi
	andl	$8380416, %esi
	orl	%esi, %eax
	movd	%eax, %xmm0
	jmp	.L53
.L175:
	sall	$13, %eax
	orl	%esi, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm1
	jmp	.L49
.L51:
	cmpl	$31, %edx
	je	.L176
	addl	$112, %edx
	sall	$23, %edx
	sall	$13, %eax
	orl	%r10d, %eax
	orl	%eax, %edx
	movd	%edx, %xmm0
.L53:
	subss	%xmm9, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm6
	jb	.L55
	testb	%bpl, %bpl
	jne	.L126
	cmpq	%r9, %r15
	jne	.L126
.L55:
	addq	$1, %r9
	addq	$6, %r8
	cmpq	%r9, %r11
	je	.L177
.L61:
	movq	%r8, %r10
	movzwl	(%r8), %eax
	movl	%eax, %esi
	sall	$16, %esi
	andl	$-2147483648, %esi
	movl	%eax, %edx
	shrw	$10, %dx
	andl	$1023, %eax
	andl	$31, %edx
	jne	.L43
	movd	%esi, %xmm0
	testl	%eax, %eax
	je	.L45
	.p2align 4
.L44:
	movl	%eax, %r12d
	addl	%eax, %eax
	addl	$1, %edx
	testb	$4, %ah
	je	.L44
	movl	%edi, %eax
	subl	%edx, %eax
	sall	$23, %eax
	orl	%esi, %eax
	sall	$14, %r12d
	andl	$8380416, %r12d
	orl	%r12d, %eax
	movd	%eax, %xmm0
	jmp	.L45
.L176:
	sall	$13, %eax
	orl	%r10d, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm0
	jmp	.L53
.L126:
	movq	56(%rsp), %rax
	addq	%rbx, %rax
	cmpq	%r13, %rax
	jl	.L58
	cmpq	424(%rsp), %rax
	jge	.L58
	movq	400(%rsp), %rsi
	movq	%r15, (%rsi,%rax,8)
.L58:
	cmpq	%r14, %rax
	jl	.L59
	cmpq	440(%rsp), %rax
	jge	.L59
	movq	408(%rsp), %rsi
	movq	%r9, (%rsi,%rax,8)
.L59:
	addq	$1, %rbx
	cmpq	%rbx, %rcx
	jne	.L55
.L23:
	movaps	128(%rsp), %xmm6
	movaps	144(%rsp), %xmm7
	movaps	160(%rsp), %xmm8
	movaps	176(%rsp), %xmm9
	movaps	192(%rsp), %xmm10
	movaps	208(%rsp), %xmm11
	addq	$232, %rsp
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
.L177:
	.cfi_restore_state
	movq	64(%rsp), %r12
.L42:
	addq	$1, %r12
	cmpq	$1, %r12
	jg	.L164
	cmpq	%rcx, %rbx
	jge	.L178
.L62:
	testq	%r12, %r12
	jne	.L120
	movq	456(%rsp), %r9
	movq	464(%rsp), %r11
.L41:
	cmpq	%r9, %r11
	jle	.L42
	leaq	(%r9,%r9,2), %rax
	movq	336(%rsp), %rsi
	leaq	(%rsi,%rax,2), %r8
	movq	%r12, 64(%rsp)
	jmp	.L61
.L178:
	movq	56(%rsp), %rcx
	jmp	.L25
.L66:
	cmpl	$31, %ecx
	je	.L179
	addl	$112, %ecx
	sall	$23, %ecx
	sall	$13, %eax
	orl	%r8d, %eax
	orl	%eax, %ecx
	movd	%ecx, %xmm0
.L68:
	movzwl	2(%rdx), %eax
	movl	%eax, %ecx
	sall	$16, %ecx
	andl	$-2147483648, %ecx
	movl	%eax, %r9d
	shrw	$10, %r9w
	andl	$1023, %eax
	andl	$31, %r9d
	jne	.L70
	movd	%ecx, %xmm1
	testl	%eax, %eax
	je	.L72
	.p2align 4
.L71:
	movl	%eax, %r8d
	addl	%eax, %eax
	addl	$1, %r9d
	testb	$4, %ah
	je	.L71
	movl	$113, %eax
	subl	%r9d, %eax
	sall	$23, %eax
	orl	%ecx, %eax
	sall	$14, %r8d
	andl	$8380416, %r8d
	orl	%r8d, %eax
	movd	%eax, %xmm1
	jmp	.L72
.L179:
	sall	$13, %eax
	orl	%r8d, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm0
	jmp	.L68
.L70:
	cmpl	$31, %r9d
	je	.L180
	addl	$112, %r9d
	sall	$23, %r9d
	sall	$13, %eax
	orl	%ecx, %eax
	orl	%eax, %r9d
	movd	%r9d, %xmm1
.L72:
	movzwl	4(%rdx), %eax
	movl	%eax, %ecx
	sall	$16, %ecx
	andl	$-2147483648, %ecx
	movl	%eax, %edx
	shrw	$10, %dx
	andl	$1023, %eax
	andl	$31, %edx
	jne	.L74
	movd	%ecx, %xmm3
	testl	%eax, %eax
	je	.L76
	.p2align 4
.L75:
	movl	%eax, %r8d
	addl	%eax, %eax
	addl	$1, %edx
	testb	$4, %ah
	je	.L75
	movl	$113, %eax
	subl	%edx, %eax
	sall	$23, %eax
	orl	%ecx, %eax
	sall	$14, %r8d
	andl	$8380416, %r8d
	orl	%r8d, %eax
	movd	%eax, %xmm3
	jmp	.L76
.L180:
	sall	$13, %eax
	orl	%ecx, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm1
	jmp	.L72
.L74:
	cmpl	$31, %edx
	je	.L181
	addl	$112, %edx
	sall	$23, %edx
	sall	$13, %eax
	orl	%ecx, %eax
	orl	%eax, %edx
	movd	%edx, %xmm3
.L76:
	comiss	%xmm10, %xmm6
	jb	.L78
	testb	%r15b, %r15b
	jne	.L128
	cmpq	%rsi, %r13
	jne	.L128
	comiss	%xmm11, %xmm6
	jb	.L84
	jmp	.L116
.L181:
	sall	$13, %eax
	orl	%ecx, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm3
	jmp	.L76
.L128:
	movq	56(%rsp), %rax
	addq	%rbx, %rax
	cmpq	416(%rsp), %rax
	jl	.L82
	cmpq	424(%rsp), %rax
	jge	.L82
	movq	400(%rsp), %rcx
	movq	%r13, (%rcx,%rax,8)
.L82:
	cmpq	432(%rsp), %rax
	jl	.L83
	cmpq	440(%rsp), %rax
	jge	.L83
	movq	408(%rsp), %rcx
	movq	%rsi, (%rcx,%rax,8)
.L83:
	addq	$1, %rbx
	cmpq	%rbx, 384(%rsp)
	je	.L23
.L78:
	comiss	%xmm11, %xmm6
	jb	.L84
	testb	%r15b, %r15b
	jne	.L116
	cmpq	%r13, %r14
	je	.L84
.L116:
	movq	56(%rsp), %rax
	addq	%rbx, %rax
	cmpq	416(%rsp), %rax
	jl	.L87
	cmpq	424(%rsp), %rax
	jge	.L87
	movq	400(%rsp), %rcx
	movq	%r13, (%rcx,%rax,8)
.L87:
	cmpq	432(%rsp), %rax
	jl	.L88
	cmpq	440(%rsp), %rax
	jge	.L88
	movq	408(%rsp), %rcx
	movq	%r14, (%rcx,%rax,8)
.L88:
	addq	$1, %rbx
	cmpq	%rbx, 384(%rsp)
	je	.L23
.L84:
	comiss	%xmm2, %xmm6
	jb	.L89
	testb	%r15b, %r15b
	jne	.L131
	cmpq	%r13, %r12
	je	.L89
.L131:
	movq	56(%rsp), %rax
	addq	%rbx, %rax
	cmpq	416(%rsp), %rax
	jl	.L92
	cmpq	424(%rsp), %rax
	jge	.L92
	movq	400(%rsp), %rcx
	movq	%r13, (%rcx,%rax,8)
.L92:
	cmpq	432(%rsp), %rax
	jl	.L93
	cmpq	440(%rsp), %rax
	jge	.L93
	movq	408(%rsp), %rcx
	movq	%r12, (%rcx,%rax,8)
.L93:
	addq	$1, %rbx
	cmpq	%rbx, 384(%rsp)
	je	.L23
.L89:
	subss	%xmm7, %xmm0
	subss	%xmm8, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	subss	%xmm9, %xmm3
	movaps	%xmm3, %xmm0
	mulss	%xmm3, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm6
	jb	.L94
	movq	64(%rsp), %rdx
	addq	$3, %rdx
	testb	%r15b, %r15b
	jne	.L133
	cmpq	%rdx, %r13
	je	.L94
.L133:
	movq	56(%rsp), %rax
	addq	%rbx, %rax
	cmpq	416(%rsp), %rax
	jl	.L97
	cmpq	424(%rsp), %rax
	jge	.L97
	movq	400(%rsp), %rcx
	movq	%r13, (%rcx,%rax,8)
.L97:
	cmpq	432(%rsp), %rax
	jl	.L98
	cmpq	440(%rsp), %rax
	jge	.L98
	movq	408(%rsp), %rcx
	movq	%rdx, (%rcx,%rax,8)
.L98:
	addq	$1, %rbx
	cmpq	%rbx, 384(%rsp)
	je	.L23
.L94:
	addq	$4, %rsi
	addq	$24, %rdi
	movq	72(%rsp), %rax
	cmpq	%rax, %rsi
	je	.L182
.L99:
	movq	%rsi, 64(%rsp)
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rsi, %rdx
	movq	%rbp, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm10
	leaq	1(%rsi), %r14
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%r14, %rdx
	movq	%rbp, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm11
	leaq	2(%rsi), %r12
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%r12, %rdx
	movq	%rbp, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm2
	movq	%rdi, %rdx
	movzwl	(%rdi), %eax
	movl	%eax, %r8d
	sall	$16, %r8d
	andl	$-2147483648, %r8d
	movl	%eax, %ecx
	shrw	$10, %cx
	andl	$1023, %eax
	andl	$31, %ecx
	jne	.L66
	movd	%r8d, %xmm0
	testl	%eax, %eax
	je	.L68
	.p2align 4
.L67:
	movl	%eax, %r9d
	addl	%eax, %eax
	addl	$1, %ecx
	testb	$4, %ah
	je	.L67
	movl	$113, %eax
	subl	%ecx, %eax
	sall	$23, %eax
	orl	%r8d, %eax
	sall	$14, %r9d
	andl	$8380416, %r9d
	orl	%r9d, %eax
	movd	%eax, %xmm0
	jmp	.L68
.L182:
	movq	112(%rsp), %r14
	movq	%rax, %r15
.L100:
	cmpq	%r15, %r14
	jle	.L102
	movzbl	127(%rsp), %esi
	xorl	$1, %esi
	movq	%r13, %r12
	movq	%rbp, %r13
	movq	416(%rsp), %rdi
	movq	432(%rsp), %rbp
	jmp	.L108
.L158:
	movq	%rsi, %r15
	jmp	.L100
.L107:
	addq	$1, %rbx
	cmpq	%rbx, 384(%rsp)
	je	.L23
.L103:
	addq	$1, %r15
	cmpq	%r14, %r15
	je	.L183
.L108:
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%r15, %rdx
	movq	%r13, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm6
	jb	.L103
	testb	%sil, %sil
	jne	.L135
	cmpq	%r15, %r12
	je	.L103
.L135:
	movq	56(%rsp), %rax
	addq	%rbx, %rax
	cmpq	%rdi, %rax
	jl	.L106
	cmpq	424(%rsp), %rax
	jge	.L106
	movq	400(%rsp), %rcx
	movq	%r12, (%rcx,%rax,8)
.L106:
	cmpq	%rbp, %rax
	jl	.L107
	cmpq	440(%rsp), %rax
	jge	.L107
	movq	408(%rsp), %rcx
	movq	%r15, (%rcx,%rax,8)
	jmp	.L107
.L183:
	movq	%r13, %rbp
	movq	%r12, %r13
.L102:
	addq	$1, 80(%rsp)
	movq	80(%rsp), %rax
	movl	$0, %esi
	cmpq	$1, %rax
	jg	.L168
	cmpq	384(%rsp), %rbx
	jl	.L109
	movq	56(%rsp), %rcx
	movq	416(%rsp), %r13
	movq	432(%rsp), %r14
	jmp	.L25
.L184:
	movq	$-1, (%r10,%rbx,8)
.L112:
	addq	$1, %rbx
	cmpq	%rdx, %rbx
	je	.L23
.L113:
	movq	%rbx, %rax
	cmpq	%rbx, %r13
	jg	.L111
	cmpq	%rbx, %rcx
	jle	.L111
	movq	$-1, (%r9,%rbx,8)
.L111:
	cmpq	%rax, %r14
	jg	.L112
	cmpq	%rax, %r8
	jg	.L184
	jmp	.L112
.L164:
	movq	56(%rsp), %rcx
	jmp	.L25
.L168:
	movq	56(%rsp), %rcx
	movq	416(%rsp), %r13
	movq	432(%rsp), %r14
	jmp	.L25
	.cfi_endproc
.LFE1108:
	.text
	.globl	probe_old_d3_f16_O1
	.def	probe_old_d3_f16_O1;	.scl	2;	.type	32;	.endef
probe_old_d3_f16_O1:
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
	call	_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb
	addq	$184, %rsp
	.cfi_def_cfa_offset 8
	ret
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
