; =====================================================================
;  Parche Modbus-RTU (UART1) para el firmware original APS3010 / MS51FB9AE
;  Se coloca en la zona libre 0x2100.. y se engancha con 4 saltos:
;    0x002B  LJMP isr_patch    (vector Timer2, antes LJMP 0x03C3)
;    0x002E  LCALL init_patch  (antes LCALL 0x2012)
;    0x0109  LJMP main_patch   (fin del bucle principal, antes LJMP 0x0034)
;    0x0500  LJMP 0x0580       (desactiva el decodificador de calibración de P0.2)
;  Protocolo: Wanptek "PC Console 4.1" (ver CLAUDE.md).
; =====================================================================
	.module modbus_patch
	.area PATCH (ABS,CODE)

; ---- SFR del MS51 (página 0) ----
SFRS_   = 0x91
SBUF1   = 0x9A
SCON1   = 0xF8
T3CON_  = 0xC4
RL3_    = 0xC5
RH3_    = 0xC6
P1M1_   = 0xB3
P1M2_   = 0xB4
TA_     = 0xC7
; bits
RI1     = 0xF8
TI1     = 0xF9
EA_     = 0xAF

; ---- firmware original ----
ORIG_T2ISR = 0x03C3
ORIG_LOOP  = 0x0034
ORIG_INIT  = 0x2012
CLAMP      = 0x1DBE      ; limita consignas V/I
PWMUPD     = 0x1372      ; recalcula PWM0/PWM1
OUTTOGGLE  = 0x1FD1      ; conmuta la salida (como la tecla OUTPUT)
VSET_H  = 0x08
VSET_L  = 0x09
ISET_H  = 0x0A
ISET_L  = 0x0B
UIMODE  = 0x10           ; >=4: en el menú de configuración
MBID    = 0x0D           ; ID (menú 1)
BAUDIX  = 0x11           ; índice de baudios 0..3 (menú 5)
VMEAS   = 0x6A           ; V medida (hi, lo)
IMEAS   = 0x6E           ; I medida (hi, lo)
B_OUT   = 0x06           ; bit 0x20.6 salida ON
B_BIGE  = 0x04           ; bit 0x20.4 orden de bytes (1 = big-endian)
B_CC    = 0x00           ; bit 0x20.0 CC
B_ALARM = 0x03           ; bit 0x20.3 alarma/protección
VMAX    = 3100
IMAX    = 10200

; ---- XRAM (no la usa el firmware original) ----
X_RXLEN = 0x0200
X_SIL   = 0x0201
X_TXLEN = 0x0202
X_TXIDX = 0x0203
X_TMO   = 0x0204
X_BAUD  = 0x0205
X_OUTRQ = 0x0206
X_UPD   = 0x0207
RXBUF   = 0x0210
RXMAX   = 48
TXBUF   = 0x0240
REGTAB  = 0x0270

	.org 0x2100
; =====================================================================
;  ISR: se ejecuta en cada interrupción de Timer2 (200 us) antes de la original
; =====================================================================
isr_patch::
	push acc
	push b
	push psw
	push dpl
	push dph
	mov a,SFRS_
	jnz isr_out
	mov dptr,#X_SIL          ; contador de silencio (satura en 255)
	movx a,@dptr
	inc a
	jz 1$
	movx @dptr,a
1$:	jnb RI1,isr_tx
	clr RI1
	mov dptr,#X_TMO
	movx a,@dptr
	mov b,a
	mov dptr,#X_SIL
	movx a,@dptr
	clr c
	subb a,b                 ; C=1 si silencio < timeout (misma trama)
	clr a
	movx @dptr,a
	mov dptr,#X_RXLEN
	jc 2$
	movx @dptr,a             ; trama nueva
2$:	movx a,@dptr
	cjne a,#RXMAX,3$
3$:	jnc isr_tx               ; buffer lleno: se descarta
	mov b,a
	inc a
	movx @dptr,a
	mov a,b
	add a,#<RXBUF
	mov dpl,a
	mov dph,#>RXBUF
	mov a,SBUF1
	movx @dptr,a
isr_tx:
	jnb TI1,isr_out
	clr TI1
	mov dptr,#X_TXIDX
	movx a,@dptr
	mov b,a
	mov dptr,#X_TXLEN
	movx a,@dptr
	clr c
	subb a,b
	jz isr_out
	jc isr_out
	mov a,b
	inc a
	mov dptr,#X_TXIDX
	movx @dptr,a
	mov a,b
	add a,#<TXBUF
	mov dpl,a
	mov dph,#>TXBUF
	movx a,@dptr
	mov SBUF1,a
isr_out:
	pop dph
	pop dpl
	pop psw
	pop b
	pop acc
	ljmp ORIG_T2ISR

; =====================================================================
;  Inicialización (sustituye a LCALL 0x2012)
; =====================================================================
init_patch::
	lcall ORIG_INIT
	mov dptr,#X_RXLEN
	clr a
	movx @dptr,a             ; RXLEN
	inc dptr
	mov a,#0xFF
	movx @dptr,a             ; SIL
	inc dptr
	clr a
	movx @dptr,a             ; TXLEN
	inc dptr
	movx @dptr,a             ; TXIDX
	inc dptr
	mov a,#80
	movx @dptr,a             ; TMO
	inc dptr
	mov a,#0xFF
	movx @dptr,a             ; BAUD actual: forzar configuración
	clr EA_
	mov TA_,#0xAA
	mov TA_,#0x55
	mov SFRS_,#0x00
	setb EA_
	; P1.6 (TXD_1) se deja cuasi-bidireccional, como en el firmware original
	; (no compite con el programador ICP en la línea DAT). Latch a 1 por seguridad.
	setb 0x96                ; P1.6 = 1
	mov SCON1,#0x50          ; UART1 modo 1, REN_1
	ret

; =====================================================================
;  Bucle principal (sustituye a LJMP 0x0034 en 0x0109)
; =====================================================================
main_patch::
	lcall mb_poll
	ljmp ORIG_LOOP

mb_poll:
	mov a,BAUDIX             ; ¿cambió la velocidad en el menú?
	anl a,#0x03
	mov r7,a
	mov dptr,#X_BAUD
	movx a,@dptr
	xrl a,r7
	jz 10$
	mov a,r7
	movx @dptr,a
	lcall set_baud
10$:	mov dptr,#X_TXIDX       ; ¿transmitiendo?
	movx a,@dptr
	mov b,a
	mov dptr,#X_TXLEN
	movx a,@dptr
	cjne a,b,90$
	mov dptr,#X_RXLEN
	movx a,@dptr
	mov r7,a
	clr c
	subb a,#8
	jc 90$                   ; menos de 8 bytes
	mov dptr,#RXBUF+1
	movx a,@dptr
	cjne a,#0x10,11$
	mov dptr,#RXBUF+6
	movx a,@dptr
	add a,#9
	jc 80$
	mov r6,a
	cjne r6,#RXMAX+1,13$
13$:	jnc 80$                  ; no cabe: descartar
	sjmp 12$
11$:	mov r6,#8
12$:	mov a,r7
	clr c
	subb a,r6
	jc 90$                   ; incompleta
	lcall mb_frame
80$:	clr a
	mov dptr,#X_RXLEN
	movx @dptr,a
90$:	ret

set_baud:                        ; r7 = índice 0..3
	mov a,r7
	rl a
	mov r6,a
	mov dptr,#baud_tab
	movc a,@a+dptr
	mov r5,a                 ; RH3
	mov a,r6
	inc a
	movc a,@a+dptr
	mov r4,a                 ; RL3
	anl T3CON_,#0xF7         ; TR3 = 0
	mov RL3_,r4
	mov RH3_,r5
	mov T3CON_,#0x88         ; SMOD_1 = 1 (como el BSP de Nuvoton), TR3 = 1, preescalado 1/1
	mov a,r7
	mov dptr,#tmo_tab
	movc a,@a+dptr
	mov dptr,#X_TMO
	movx @dptr,a
	ret

; 16 MHz / 16 / N  ->  2400: N=417, 4800: 208, 9600: 104, 19200: 52
baud_tab:
	.db 0xFE,0x5F, 0xFF,0x30, 0xFF,0x98, 0xFF,0xCC
; fin de trama por silencio, en ticks de 200 us (> 3,5 caracteres)
tmo_tab:
	.db 80, 40, 20, 12

; =====================================================================
;  Procesa una trama completa de r6 bytes en RXBUF
; =====================================================================
mb_frame:
	mov a,r6
	add a,#0xFE
	mov r4,a
	mov dptr,#RXBUF
	lcall crc_buf            ; dptr apunta al CRC recibido
	movx a,@dptr
	xrl a,r2
	jnz 99$
	inc dptr
	movx a,@dptr
	xrl a,r3
	jnz 99$
	mov dptr,#RXBUF
	movx a,@dptr
	cjne a,MBID,99$          ; no es para nosotros
	inc dptr
	movx a,@dptr
	mov r7,a                 ; función
	inc dptr
	movx a,@dptr
	mov r5,a                 ; dirección alta
	inc dptr
	movx a,@dptr
	mov r4,a                 ; dirección baja
	inc dptr
	movx a,@dptr
	mov r3,a                 ; cantidad/valor alto
	inc dptr
	movx a,@dptr
	mov r2,a                 ; cantidad/valor bajo
	mov dptr,#TXBUF
	mov a,MBID
	movx @dptr,a
	inc dptr
	mov a,r7
	movx @dptr,a
	cjne r7,#0x03,20$
	ljmp fc03
20$:	cjne r7,#0x10,21$
	ljmp fc10
21$:	cjne r7,#0x01,22$
	ljmp fc01
22$:	cjne r7,#0x05,23$
	ljmp fc05
23$:	mov a,#0x01
	ljmp mb_exc
99$:	ret

; ---- 0x03: leer registros 0..7 ----
fc03:
	mov a,r5
	jz 1$
	ljmp exc02
1$:	mov a,r3
	jnz 2$
	mov a,r2
	jnz 3$
2$:	ljmp exc03
3$:	add a,r4
	add a,#(256-9)
	jnc 4$
	ljmp exc02
4$:	lcall build_regs
	mov a,r2
	add a,r2
	mov r1,a                 ; nº de bytes
	mov dptr,#TXBUF+2
	movx @dptr,a
	mov a,r4
	add a,r4
	mov r0,a                 ; offset en REGTAB
	mov r6,#3                ; offset en TXBUF
5$:	mov a,r0
	add a,#<REGTAB
	mov dpl,a
	mov dph,#>REGTAB
	movx a,@dptr
	mov b,a
	mov a,r6
	add a,#<TXBUF
	mov dpl,a
	mov dph,#>TXBUF
	mov a,b
	movx @dptr,a
	inc r0
	inc r6
	djnz r1,5$
	mov a,r6
	ljmp mb_send

; ---- 0x10: escribir registros 0..2 ----
fc10:
	mov a,UIMODE
	clr c
	subb a,#4
	jc 1$
	ljmp exc06
1$:	mov a,r5
	jz 2$
	ljmp exc02
2$:	mov a,r3
	jnz 3$
	mov a,r2
	jnz 4$
3$:	ljmp exc03
4$:	add a,r4
	add a,#(256-4)
	jnc 5$
	ljmp exc02
5$:	mov dptr,#RXBUF+6
	movx a,@dptr
	mov b,a
	mov a,r2
	add a,r2
	cjne a,b,3$
	mov dptr,#X_OUTRQ
	mov a,#0xFF
	movx @dptr,a             ; sin cambio de salida
	inc dptr
	clr a
	movx @dptr,a             ; X_UPD = 0
	mov r0,#<(RXBUF+7)
	mov a,r4
	mov r1,a                 ; nº de registro
	mov a,r2
	mov r7,a                 ; contador
10$:	mov dpl,r0
	mov dph,#>RXBUF
	movx a,@dptr
	mov r6,a
	inc dptr
	movx a,@dptr
	mov r5,a
	inc r0
	inc r0
	cjne r1,#0,11$
	mov a,r6                 ; control (big-endian): bit 8 = OUTCTRL
	anl a,#0x01
	mov dptr,#X_OUTRQ
	movx @dptr,a
	sjmp 19$
11$:	jb B_BIGE,12$
	mov a,r6                 ; little-endian: intercambiar
	xch a,r5
	mov r6,a
12$:	cjne r1,#1,13$
	mov VSET_H,r6
	mov VSET_L,r5
	sjmp 14$
13$:	mov ISET_H,r6
	mov ISET_L,r5
14$:	mov dptr,#X_UPD
	mov a,#1
	movx @dptr,a
19$:	inc r1
	djnz r7,10$
	mov dptr,#X_UPD
	movx a,@dptr
	jz 20$
	lcall CLAMP
	lcall PWMUPD
20$:	mov dptr,#X_OUTRQ
	movx a,@dptr
	cjne a,#0xFF,21$
	sjmp 22$
21$:	lcall set_output
22$:	lcall copy6
	mov a,#6
	ljmp mb_send

; ---- 0x01: leer bobinas 0..5 ----
fc01:
	mov a,r5
	jz 1$
	ljmp exc02
1$:	mov a,r3
	jnz 2$
	mov a,r2
	jnz 3$
2$:	ljmp exc03
3$:	add a,r4
	add a,#(256-7)
	jnc 4$
	ljmp exc02
4$:	lcall status_bits        ; bit0 OUT, bit3 orden, bit4 CC, bit5 alarma
	mov r1,a
	mov a,r4
	jz 6$
	mov r0,a
	mov a,r1
5$:	clr c
	rrc a
	djnz r0,5$
	mov r1,a
6$:	mov a,r2
	mov r0,a
	clr a
7$:	setb c
	rlc a
	djnz r0,7$
	anl a,r1
	mov dptr,#TXBUF+3
	movx @dptr,a
	mov dptr,#TXBUF+2
	mov a,#1
	movx @dptr,a
	mov a,#4
	ljmp mb_send

; ---- 0x05: escribir una bobina (0 = salida; 1 y 2 se aceptan sin efecto) ----
fc05:
	mov a,r5
	jz 1$
	ljmp exc02
1$:	mov a,r4
	add a,#(256-3)
	jnc 2$
	ljmp exc02
2$:	mov a,r2
	jnz 3$
	mov a,r3
	jz 4$
	cjne a,#0xFF,3$
	mov a,#1
	sjmp 4$
3$:	ljmp exc03
4$:	mov b,a
	mov a,UIMODE
	clr c
	subb a,#4
	jc 5$
	ljmp exc06
5$:	mov a,r4
	jnz 6$
	mov a,b
	lcall set_output
6$:	lcall copy6
	mov a,#6
	ljmp mb_send

; =====================================================================
;  Utilidades
; =====================================================================
exc02:	mov a,#2
	sjmp mb_exc
exc03:	mov a,#3
	sjmp mb_exc
exc06:	mov a,#6
mb_exc:                          ; a = código de excepción
	mov dptr,#TXBUF+2
	movx @dptr,a
	mov dptr,#TXBUF+1
	movx a,@dptr
	orl a,#0x80
	movx @dptr,a
	mov a,#3
mb_send:                         ; a = bytes en TXBUF (sin CRC)
	mov r6,a
	mov r4,a
	mov dptr,#TXBUF
	lcall crc_buf
	mov a,r2
	movx @dptr,a
	inc dptr
	mov a,r3
	movx @dptr,a
	mov a,r6
	add a,#2
	mov dptr,#X_TXLEN
	movx @dptr,a
	mov a,#1
	mov dptr,#X_TXIDX
	movx @dptr,a
	mov dptr,#TXBUF
	movx a,@dptr
	mov SBUF1,a
	ret

set_output:                      ; a = 0/1 deseado
	jz 1$
	jb B_OUT,9$
	sjmp 2$
1$:	jnb B_OUT,9$
2$:	lcall OUTTOGGLE
9$:	ret

status_bits:                     ; a = OUT | BIGE<<3 | CC<<4 | ALARM<<5
	clr a
	jnb B_OUT,1$
	orl a,#0x01
1$:	jnb B_BIGE,2$
	orl a,#0x08
2$:	jnb B_CC,3$
	orl a,#0x10
3$:	jnb B_ALARM,4$
	orl a,#0x20
4$:	ret

build_regs:                      ; REGTAB = 8 registros en orden de envío
	mov dptr,#REGTAB
	lcall status_bits        ; estado0 (big-endian): byte alto = bits 8..13
	movx @dptr,a
	inc dptr
	clr a
	movx @dptr,a
	inc dptr
	movx @dptr,a             ; estado1 = 0
	inc dptr
	movx @dptr,a
	inc dptr
	mov r0,#VMEAS
	lcall put_ind
	mov r0,#IMEAS
	lcall put_ind
	mov r0,#VSET_H
	lcall put_ind
	mov r0,#ISET_H
	lcall put_ind
	mov r6,#>VMAX
	mov r7,#<VMAX
	lcall put16
	mov r6,#>IMAX
	mov r7,#<IMAX
	ljmp put16

put_ind:                         ; r0 -> (hi, lo)
	mov a,@r0
	mov r6,a
	inc r0
	mov a,@r0
	mov r7,a
put16:                           ; r6 = hi, r7 = lo
	jb B_BIGE,1$
	mov a,r7
	movx @dptr,a
	inc dptr
	mov a,r6
	sjmp 2$
1$:	mov a,r6
	movx @dptr,a
	inc dptr
	mov a,r7
2$:	movx @dptr,a
	inc dptr
	ret

copy6:                           ; TXBUF[0..5] = RXBUF[0..5]
	mov r0,#0
1$:	mov a,r0
	add a,#<RXBUF
	mov dpl,a
	mov dph,#>RXBUF
	movx a,@dptr
	mov b,a
	mov a,r0
	add a,#<TXBUF
	mov dpl,a
	mov dph,#>TXBUF
	mov a,b
	movx @dptr,a
	inc r0
	cjne r0,#6,1$
	ret

crc_buf:                         ; dptr = inicio, r4 = nº bytes -> r2 = lo, r3 = hi
	mov r2,#0xFF
	mov r3,#0xFF
1$:	movx a,@dptr
	inc dptr
	xrl a,r2
	mov r2,a
	mov r1,#8
2$:	clr c
	mov a,r3
	rrc a
	mov r3,a
	mov a,r2
	rrc a
	mov r2,a
	jnc 3$
	xrl a,#0x01
	mov r2,a
	mov a,r3
	xrl a,#0xA0
	mov r3,a
3$:	djnz r1,2$
	djnz r4,1$
	ret

patch_end::
