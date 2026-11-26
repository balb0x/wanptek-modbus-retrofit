# Análisis del firmware original (volcado_original2.bin)

Herramienta: `firmware/analysis/dis51.py` (desensamblador 8051 propio, recorrido recursivo).
Listado: `firmware/analysis/firmware.asm`. Compilado con Keil C51 (rutinas ?C?CCASE en 0x08C8, etc.).

## Mapa de memoria
| Zona | Contenido |
|---|---|
| 0x0000–0x002D | Vectores. Solo se usan reset (→0x1BA8) y **Timer2 (0x002B → 0x03C3)**; el resto son RETI |
| 0x002E–0x2097 | Código (el bucle principal empieza en 0x002E, pisando los vectores altos: no hay ISR de UART1 en 0x007B) |
| 0x20A0–0x37FF | **Libre (~6 kB)** |
| 0x3800–0x3BFF | Calibración/ajustes, páginas de 128 B escritas por IAP (IAPAH 0x3A/0x3B…) |
| 0x3C00–0x3C7E | Registro creciente (FF→00), cambia en cada arranque |

## UART: no existe
- Ninguna instrucción toca SCON/SBUF (UART0), SCON_1/SBUF_1 (UART1), T3CON/RL3 (baudios UART1) ni EIE1.
  Búsqueda por bytes en toda la flash: 0 coincidencias.
- **P1.6 (pin D / TXD_1) nunca se usa**: queda en modo quasi‑bidireccional con P1=0xF5 → alto débil
  (por eso se mide alto).
- Conclusión: el menú muestra ID/baudios (código de interfaz compartido) pero **este firmware no tiene
  Modbus**. Confirmado el rumor de YouTube.

## P0.2 (pin S): protocolo de calibración de fábrica (solo recepción)
P0.2 = entrada (P0M1.2=1, P0M2.2=0). Se muestrea en la ISR de Timer2 (periodo 200 µs, 16 MHz,
reload 0xF380) una de cada 5 interrupciones → **resolución 1 ms**. Decodificador en 0x0500–0x0572:

- Línea en reposo alta (pull‑up). Cada símbolo = pulso BAJO medido en ms, terminado al volver a alto.
- Bajo de **6–9 ms** = sincronismo (inicia trama). ≥10 ms se ignora.
- Bajo **≤2 ms = bit 0**, **3–5 ms = bit 1**. MSB primero. 24 bits = 3 bytes.
- Válida si **byte0 + byte1 + byte2 ≡ 0 (mod 256)**. Entonces 0x4C=byte0 (orden), 0x41=byte1 (paso),
  flag 0x4F=1 → atendida en el bucle principal (0x0103).

byte1 (paso, 0x53:0x54 con signo): 1=+1, 2=−1, 3=+10, 4=−10, 5=+100, 6=−100, 7=+1000, 8=−1000.

byte0 (orden, tabla ?C?CCASE en 0x018B):
| Orden | Destino | Efecto aparente |
|---|---|---|
| 0x01 | 0x01B9 | ajusta [0x60:61] += paso; V=0, I=1000 |
| 0x02 | 0x01D4 | ajusta [0x72:73] += paso; V=1000, I=0 |
| 0x03 | 0x01EF | V=I=0; paso>0x7FFF borra [0x6C..],[0x70..]; si no, captura medidas en [0x70],[0x6C] |
| 0x04/0x05 | 0x023C/0x0240 | ajusta [0x64:65]/[0x62:63]; V=3000, I=500 |
| 0x06 | 0x025C | ajusta [0x68:69]; V=500, I=10000 |
| 0x07 | 0x0278 | ajusta [0x66:67]; V=500, I=10200 |
| 0x62 | 0x0294 | V=3100, I += paso |
| 0x63 | 0x02A8 | V += paso, I=10200 |
| 0xBE/0xBF | 0x02C2/0x0312 | calcula ganancia con aritmética de 32 bits → [0x62]/[0x66] |
| 0xFD | 0x0372 | conmuta flag 0x20.6 (¿salida ON/OFF?) |
| 0xFE | 0x0389 | si paso=0: LCALL 0x1E5E (¿guardar calibración?) |
| 0xFF | 0x039D | si paso=0: LCALL 0x1238 (¿valores por defecto?) |

0x08:09 y 0x0A:0B parecen las consignas internas de V e I (centésimas de V, milésimas de A).
⚠️ Son órdenes de **calibración**: enviar la equivocada puede descalibrar la fuente (hay copia).

## Pines (inicialización en 0x1FF3)
P0M1=0x1C P0M2=0xC2 P0=0xE1 · P1M1=0x02 P1M2=0x1C P1=0xF5 · P3M1=0x01 P3M2=0xFE.
TM1629C: P0.7 (STB), P0.6 (CLK), P0.5 (DIO). Zumbador probable en P1.3 (conmutado en la ISR).

## Mapa de variables (RAM interna, valores de 16 bits en big‑endian)
| Dirección | Significado | Evidencia |
|---|---|---|
| 0x08:09 | **V configurada** (centésimas de V) | encoder V ±1/10/100/1000 (0x1704/0x17CA); límite 3100 en 0x1DBE |
| 0x0A:0B | **I configurada** (milésimas de A) | encoder I (0x1D2B…); límite 10200 en 0x1DBE |
| 0x6A:6B (idata) | **V medida** (0,01 V) | 0x0AC9: (ADC − offset[0x70]) × ganancia[0x62] |
| 0x6E:6F (idata) | **I medida** (0,001 A) | 0x0AC9: (ADC − offset[0x6C]) × ganancia[0x66] − 2 |
| bit 0x20.6 | **Salida ON** | 0x1FD1 conmuta; 0x1372 pone PWM a 0 si está a 0 |
| bit 0x20.0 | ¿Indicador CC? (salida ON y P3.0 alto) | 0x0BE0 |
| bit 0x20.7 | Estado de la salida al arrancar (menú 2) | 0x1608 |
| bit 0x20.1 | Brillo (menú 3) | 0x1777 |
| bit 0x20.5 | Pitido activado (menú 4) | 0x17C0 → zumbador 0x49:4A |
| 0x0D | **ID Modbus** 0–31 (menú 1) | 0x1754: decrementa con vuelta a 0x1F |
| 0x11 | **Índice de baudios** 0–3 (menú 5) | 0x1797: vuelta a 3 |
| bit 0x20.4 | Orden de bytes (menú 6) | 0x17AC |
| 0x10 | Modo de interfaz: 1 = normal, 4–9 = opciones del menú | 0x14D8 entra al menú (y apaga la salida) |
| 0x60/0x64, 0x72/0x68 | Offset/ganancia de PWM de V e I | 0x1372 |
| 0x62/0x66, 0x70/0x6C | Ganancia/offset de las medidas de V e I | 0x0AC9 |

- PWM0 = V, PWM1 = I (periodo 0x3FFF, 14 bits). `sub_1372` recalcula ambos PWM desde 0x08–0x0B.
- `sub_1DBE` limita las consignas (V ≤ 3100, I ≤ 10200; negativo → 0). Tras cambiar una consigna,
  el firmware llama a 0x1DBE y luego a 0x1372.
- ADC: AIN5 y AIN6 alternos, 1024 muestras cada uno, en la ISR de Timer2; flag 0x4D=1 → 0x0AC9.
- Pila: SP=0x83 (idata 0x84–0xFF). RAM directa 0x00–0x83 ocupada. **XRAM (768 B) sin usar** → buffers del parche.
- Reloj: CKDIV=0 → 16 MHz (HIRC). UART1 y Timer3 sin usar.

## Diseño del parche (pendiente de implementar)
- **Vector Timer2 (0x002B)**: `LJMP 0x03C3` → `LJMP isr_patch` (en la zona libre). Cada 200 µs:
  lee RI_1/TI_1, mete y saca bytes del buffer en XRAM, detecta el fin de trama por silencio
  (3,5 caracteres) y luego `LJMP 0x03C3` (ISR original intacta).
- **Bucle principal (0x0109)**: `LJMP 0x0034` → `LJMP main_patch`. Procesa la trama completa: CRC,
  ID, funciones 0x03/0x10/0x01/0x05, aplica consignas (escribe 0x08–0x0B, llama a 0x1DBE y 0x1372;
  la salida con la misma lógica que 0x1FDA) y arranca la respuesta. Luego `LJMP 0x0034`.
- **Init (0x002E)**: `LCALL 0x2012` → `LCALL init_patch` (llama a 0x2012 y configura UART1 + Timer3
  según 0x11; P1.6 a push‑pull, P0.2 entrada).
- Baudios UART1 = 16 MHz / 16 / (65536 − RH3:RL3): 2400 → 417, 4800 → 208, 9600 → 104, 19200 → 52.
- ⚠️ Mientras haya UART en P0.2, el decodificador de calibración verá basura; protegido por su
  suma de comprobación, pero conviene neutralizarlo (p. ej. saltar 0x0500 cuando el UART esté activo).

## Opciones para tener control desde el PC
1. **Parchear el firmware original**: añadir UART1 + Modbus en la zona libre (0x20A0–0x37FF),
   enganchado al bucle principal / ISR Timer2, leyendo y escribiendo las variables de consigna.
   Conserva calibración y comportamiento. Reversible (hay volcado y el chip está desbloqueado).
   Falta: identificar las variables de consigna normal, medidas, salida ON/OFF y la ID/baudios del menú.
2. Usar el protocolo de P0.2: solo recibe, pensado para calibración. Desaconsejado.
3. Firmware completo propio: ya no hace falta salvo que el parche resulte inviable.
