# Placa pasarela Wi-Fi para la APS3010 — requisitos (borrador)

Estado: **en definición**. Herramienta: KiCad. Montaje: a mano por el usuario (posible PCBA parcial en JLCPCB).

## Función
Placa interna a la fuente que:
1. Hace de **maestro Modbus** del MS51 (firmware parcheado) por el conector VSGDR → control de V, I y salida.
2. **Mide rápido** tensión y corriente en la salida (INA228/INA229 + shunt Kelvin).
3. **Corta físicamente la salida** (SAFE) en hardware y por firmware.
4. Sirve una **web embebida por Wi-Fi** (gráficas, sesiones, comparar, CSV, perfiles automáticos).
5. (Opcional) Reprograma el MS51 por ICP (S, D, R).

## Datos de la fuente ya medidos
| Dato | Valor |
|---|---|
| Masa | G del conector VSGDR = negativo de salida = masa del raíl USB |
| Alimentación disponible | Raíl `+ +` del cargador USB (IP6525S): **12 V** (salida OFF; falta medir con salida ON y carga) |
| UART del MS51 | S = RX (P0.2, con pull-up), D = TX (P1.6), 3,3 V |
| Máximos de salida | 31,00 V / 10,200 A (límites del firmware) |
| Corte actual de la fuente | **Ninguno**: el OFF solo pone las consignas a 0 (sub_1372) |

## Decisiones tomadas
- Alimentación: raíl USB 12 V → buck → 3,3 V. **No** usar el pin V (3,3 V del MS51).
- Shunt y corte en el **positivo** (la masa queda continua).
- Corte físico de la salida: **sí**. Propuesta: híbrido MOSFET + relé (ver abajo).
- Montaje a mano → preferir encapsulados soldables (SOIC/SOT/VSSOP; evitar QFN sin necesidad).

## Bloques (propuesta, pendiente de validar componente a componente)
| Bloque | Propuesta |
|---|---|
| MCU | ESP32-S3-WROOM-1 (doble núcleo, USB nativo) |
| Medida | INA228 (I²C) o INA229 (SPI), shunt 2 mΩ de 4 terminales (20 mV a 10 A) |
| Corte | MOSFET N back-to-back en el positivo + driver high-side con bomba de carga + relé en serie |
| Protección hardware | Sobrecorriente por comparador/ALERT → apaga el driver sin pasar por el firmware |
| Alimentación | Buck 12 V → 3,3 V de salida fija + condensadores para los picos del Wi-Fi |
| Enlace MS51 | Conector a VSGDR, 1 kΩ en serie en TX, TVS |

## Secuencia de corte (híbrido)
- Apagar: MOSFET abre (µs) → relé abre sin corriente (sin arco).
- Encender: relé cierra sin corriente → MOSFET conduce (posible arranque suave).

## Decisiones del 2026-11-13
- Corte híbrido **aprobado**: MOSFET N en antiserie + relé, en el positivo, con disparo por hardware.
- **Sin hilos de sense**: cada borne tiene un único cable (rojo/negro) directo a la placa de potencia →
  la fuente regula en su placa. La placa se **intercala en el cable rojo**. Caída añadida estimada
  50–80 mV a 10 A (medible con el INA y compensable subiendo la consigna por Modbus).
- Montaje a mano con aire caliente, placa calefactora y microscopio → se admiten **0603, QFN, VSSOP**.

## Punto crítico de diseño: driver de puerta flotante
La salida conmutada va de **0 a 31 V** (p. ej. 0,8 V para probar un chip): el driver de los MOSFET no
puede alimentarse de la propia salida. Hace falta una **alimentación de puerta flotante** respecto al
source común (driver fotovoltaico, o driver aislado + mini fuente aislada desde los 12 V).

## Arquitectura (cerrada salvo componentes)
```
+ placa potencia ─[relé]─[shunt 2 mΩ Kelvin]─[Q1⟷Q2 antiserie]─► borne +
                              │   │                  ▲ puerta flotante
                         INA229   comparador rápido ─┤ (latch, µs, sin firmware)
                           │SPI        │              │
                         ESP32-S3 ─────┴── habilitación / rearme
                           │UART (1 kΩ)        12 V USB ─► buck ─► 3,3 V
                         VSGDR (MS51)
```
- Tensión del lado de la fuente con el corte abierto: la da el MS51 por Modbus (V real).

## Pendiente de medir o decidir
- [x] Cable rojo/negro: Ø exterior ~3 mm con aislante → probablemente 16 AWG (~1,3 mm²), válido para 10 A.
  Conexión a la placa: terminales Faston de 6,3 mm para PCB o terminal de ojal con tornillo M3
  (no clemas pequeñas). Cobre de 2 oz, potencia por planos en ambas caras con vías de unión.
- [ ] Raíl de 12 V con salida ON, con carga y con un móvil cargando.
- [x] Selección de componentes verificada con datasheets (ver tabla abajo).

## Selección de componentes (2026-11-13, verificada contra datasheets; NV = no verificado)
| Bloque | Elegido | Alternativa | Notas |
|---|---|---|---|
| Monitor V/I | **INA229** (SPI 10 MHz, 20 bits, 0–85 V, conv. ≥ 50 µs, VSSOP-10) LCSC C2846803 | INA228 (I²C) | Su ALERT tarda decenas de µs: no vale como disparo hardware |
| Disparo hardware | **INA301** (0–36 V, alerta < 1 µs, latch, VSSOP-8) LCSC C471062 | INA302/303 | Umbral en LIMIT: fijo o ajustable por el ESP32 (PWM+RC/DAC) |
| Driver de puerta | ~~UCC5304 (aislado)~~ → **UCC27511A** (no aislado, salidas OUTH/OUTL separadas, SOT-23-6; pinout verificado con TI SLUSD95A) | — | Cambio del 2026-11-13: corte en el negativo, ya no hace falta aislamiento |
| Fuente de puerta | ~~ELIMINADA (2026-11-13)~~ Murata MEJ1S1212SC (12→12 V/83 mA aislado, 1 W, **SIP-7**: pines 1 +Vin, 2 −Vin, 5 −Vout, 7 +Vout) | SN6505B + transformador | **No regulado**: carga mínima 10 % (8,3 mA); por debajo del 5 % la salida puede llegar al **doble (~24 V)** → carga mínima + zéner/LDO obligatorios (UCC5304: VDD máx. abs. 20 V, recomendado 6–18 V) |
| MOSFET ×2 | **BSC014N06NS** (60 V, 1,45 mΩ máx. @10 V, Qg 89 nC, VGS ±20 V, PG-TDSON-8; pinout 1-3 S, 4 G, 5-8 D verificado) LCSC C113391 | CSD18510Q5B (40 V: descartado por margen) | ~0,15 W cada uno a 10 A. Cambio del 2026-11-13: 40 V dejaba poco margen frente a picos de corte |
| Shunt | **Bourns CSS4J-4026K-2L00** (2 mΩ, 4 terminales, 6 W, ±50 ppm) | Vishay WSK2512 (±250 ppm) | 0,21 W a 10,2 A |
| Relé | **Song Chuan 832A-1A-12V** (bobina ~0,93 W, DC NV) | Hongfa HF115F (~0,4 W) | Debe poder cortar en carga si un MOSFET falla en corto |
| Buck | **AP63203WU** (3,8–32 V → 3,3 V fijo, 2 A, TSOT26) C780769 | TPS62933 | — |
| MCU | **ESP32-S3-WROOM-1-N8 o N16** (sin PSRAM: hasta 85 °C) | — | Las R8 solo llegan a 65 °C; TX pico 355 mA |

Riesgos abiertos: SOA de los MOSFET, capacidad DC del relé, VGS máximo y tensión en vacío del MEJ1.

## Ideas de diseño acordadas
- Secuencia del corte: apagar = MOSFET abre (µs) → relé abre sin corriente. Encender = relé cierra →
  MOSFET conduce (posible arranque suave).
- Umbral del INA301 (pin LIMIT) generado por el ESP32 (PWM+RC o DAC) → el límite de corriente de la web
  se aplica por hardware. Alerta latcheada → entrada del UCC5304 directamente; el rearme lo hace el ESP32.
- MEJ1 sin regular → zéner o LDO en su salida (VDD UCC5304 ≤ 18 V; VGS del MOSFET dentro de su máximo).
- El ESP32 debe tener acceso a S, D y R del conector VSGDR (UART al MS51 + ICP para reprogramarlo en el futuro).

## Plan de trabajo en KiCad (acordado 2026-11-13)
- Proyecto: `hardware/WanptekWifiBridge/` (creado por el usuario). KiCad **10.0.7**, CLI en
  `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe`.
- **Claude edita directamente** `.kicad_sch` / `.kicad_pcb` y verifica cada paso con `kicad-cli`
  (ERC, DRC, exportación de netlist). El usuario revisa visualmente en KiCad.
- Librerías: **símbolos propios** (INA301, UCC5304, MEJ1S1212SC) en una librería del proyecto, con pines
  por función y tipos eléctricos correctos. INA229, INA228, ESP32-S3-WROOM-1 y AP63203 ya existen en las
  librerías estándar. **Huellas**: estándar de KiCad si existen; las raras (shunt 4026, MEJ1, relé) desde
  EasyEDA/LCSC con `easyeda2kicad`, **siempre verificadas contra el datasheet**.
- Hojas: 1 Alimentación · 2 ESP32-S3 · 3 Medida (INA229 + shunt) · 4 Corte (INA301, UCC5304, MEJ1,
  MOSFET, relé) · 5 Conector VSGDR (UART + ICP).
- Orden: librería propia y símbolos → hoja 1 → resto. Layout: pistas críticas a mano (10 A, Kelvin,
  antena), sin autorouter.
- KiCAD-MCP-Server (mixelpixx): descartado por ahora (incidencia abierta de instalación en Windows 11,
  modo IPC experimental). Plan B para el layout.
- Precaución de desarrollo: con el ESP32 conectado al PC por USB, el negativo de salida queda a tierra.

## Avance del esquemático (2026-11-13)
- **Librería propia** `WanptekWifiBridge/WanptekWifiBridge.kicad_sym` (+ `sym-lib-table`): INA301, UCC5304,
  MEJ1S1212SC. Pinouts verificados con los datasheets (TI SBOS713A, TI SLUSDV5B, Murata KDC_MEJ1_F01).
  Huellas estándar de KiCad: `Package_SO:VSSOP-8_3x3mm_P0.65mm` (INA301), `Package_SO:SOIC-8_7.5x5.85mm_P1.27mm`
  (UCC5304 DWV), `Converter_DCDC:Converter_DCDC_muRata_MEJ1SxxxxSC_THT` (MEJ1, pads 1/2/5/7).
- INA301: elegida la variante **A3 (100 V/V)** → 2 mΩ × 10 A × 100 = 2,0 V en OUT (cabe en VS = 3,3 V hasta ~16 A).
  LIMIT/RESET/ALERT por definir en la hoja 4.
- **Hoja 1 Alimentación** (`alimentacion.kicad_sch`): J1 (JST-XH 2 p) → PTC **0,75 A hold** → TVS SMAJ15A →
  ferrita FB1 (0805, 600 Ω@100 MHz) → SS34 → **+12V** (47 µF electrolítico 105 °C larga vida + 10 µF). Buck AP63203WU alimentado por OR de diodos (B5819W) de +12V y **VBUS** (USB del
  ESP32, solo desarrollo) → **+3V3** (L 3,9 µH, 2×22 µF + 100 µF tántalo-polímero). LED de 3V3 y TP de 12V,
  VIN_BUCK, 3V3 y GND. ERC 0/0, netlist verificada.
- Revisión del 2026-11-13: PTC de 0,5 → 0,75 A (consumo máx. ~0,35 A en +12V y un PTC pierde ~25 % a 60 °C);
  ferrita para no devolver el ruido del buck al raíl compartido con el IP6525S; C1 de 105 °C/larga vida.
- Riesgo: el MEJ1 admite 10,8–13,2 V; tras D2 quedan ~11,5 V → si el raíl cae < ~11,3 V al cargar un móvil,
  queda fuera de rango. Decidirlo con la medida del raíl (salida ON + carga + móvil).
- Pendiente de esta hoja: MPN de L1 (3,9 µH, Isat ≥ 3 A, 4×4 mm), del PTC (1812, 0,75 A, Vmax ≥ 24 V) y de FB1
  (≥ 1 A, DCR < 0,15 Ω).
- Generadores en `hardware/tools/`: `gen_lib.py` (librería) y `gen_sheets.py` (hojas + verificación de netlist
  con kicad-cli + ERC). **Regenerar sobrescribe los .kicad_sch**: si se editan a mano en KiCad, avisar antes.
- **Hoja 2 ESP32-S3** (`esp32.kicad_sch`): ESP32-S3-WROOM-1-N8, EN con RC 10k/1µ + pulsador RESET, IO0 con
  10k + pulsador BOOT, 22µ + 100n en 3V3, LED de estado, J3 UART0 de depuración (opcional, sin 3V3).
  USB-C HRO TYPE-C-31-M-12 (CC 5k1, solo dispositivo), ESD USBLC6-2SC6, blindaje a GND por 1M || 4n7.
  Netlist verificada (141 pines). ERC: 0 errores; 13 avisos de etiquetas globales sin pareja hasta hacer las hojas 3–5.

### Mapa de GPIO (ESP32-S3)
| GPIO | Red (etiqueta global) | Hoja | Notas |
|---|---|---|---|
| IO5 | GATE_EN | 4 | Habilita el driver de los MOSFET. **Pull-down en hoja 4** (corte abierto en arranque) |
| IO4 | RELE_ON | 4 | Driver del relé. **Pull-down en hoja 4** |
| IO10–13 | INA_CS / INA_MOSI / INA_SCK / INA_MISO | 3 | SPI del INA229 por IOMUX (FSPI) |
| IO14 | INA_ALERT | 3 | ALERT del INA229 (open-drain → pull-up). **También abre el corte** (AND de diodo, hoja 4) |
| IO17 | MS_TX | 5 | UART1 TX → S (RX del MS51 / ICP_CLK), 1 kΩ en serie en hoja 5 |
| IO18 | MS_RX | 5 | UART1 RX ← D (TX del MS51 / ICP_DAT) |
| IO8 | MS_RST | 5 | R del VSGDR (nRESET del MS51, para ICP) |
| IO19/20 | USB_DN / USB_DP | 2 | USB nativo |
| IO21 | LED_EST | 2 | LED de estado |
| IO43/44 | TXD0 / RXD0 | 2 | J3 depuración |
| IO0 | BOOT | 2 | Strapping; IO3, IO45, IO46 sin conectar |
| Libres | IO1, IO2, IO6, IO7, IO9, IO15, IO16, IO35–42, IO47, IO48 | — | Para ampliaciones (IO6/7/9/15 quedaron libres al quitar el INA301, 2026-11-17) |
- **Hoja 3 Medida** (`medida.kicad_sch`): shunt RS1 2 mΩ 4 terminales (huella **provisional** BVR4026: verificar
  contra el plano de pads de Bourns CSS4J-4026 antes del layout; las copias del datasheet difieren 4,70/4,90 mm),
  INA229 por SPI (VBUS = VOUT, en el borne +; ADCRANGE = 1 → 78,125 nV/LSB ≈ 39 µA/LSB), pull-ups en ALERT y CS.
  Tomas Kelvin SENSE_P/SENSE_N como etiquetas globales (las comparte el INA301). Sin filtro RC en IN±.
- **Hoja 5 Conector VSGDR** (`vsgdr.kicad_sch`): J4 1×5 (tipo de conector por confirmar), 1 kΩ en serie en S, D y R,
  V sin usar, TP en S y D para el analizador lógico. Sin TVS (enlace interno, misma masa; las 1 kΩ limitan a ~3 mA).
- Redes de potencia entre hojas: RELE_OUT (relé → shunt), MOS_IN (shunt → MOSFET), VOUT (borne +).
  ERC actual: 1 error (VBUS del INA229 sin driver) + 8 avisos de etiquetas, todos esperan a la hoja 4.

- **Hoja 4 Corte** (`corte.kicad_sch`, A3). Decisiones del 2026-11-13: MOSFET de 60 V, arranque suave, OUT del INA301
  al ADC (IO9, antes IO1), conectores de potencia **Faston 6,3 mm para PCB**.
  - Potencia: J5 Faston → K1 (TE T9AS1D12-12, antes Song Chuan 832A-1A-C 12VDC: mismo taladrado; 20 A 28 VDC resistiva) → shunt (hoja 3) →
    Q1/Q2 BSC014N06NS en antiserie (surtidores unidos = MOS_S) → J6 Faston. TVS SMBJ33A en MOS_IN y en VOUT.
  - Relé: AO3400A + 100 Ω, 100k a masa en puerta, B5819W de libre circulación.
  - Puerta flotante: MEJ1 → VDD_ISO/MOS_S con carga mínima 1k2 (1206), zéner BZT52C15, 4µ7 + 100n (≤ 10 µF).
  - Driver UCC5304: R_on 470 Ω (arranque suave), R_off 22 Ω + B5819W, 10k puerta-surtidor.
  - Disparo hardware: INA301A3 (Kelvin compartido) → ALERT (pull-up 10k) → 74LVC1G08 (AND con GATE_EN, 100k a masa)
    → IN del UCC5304. RESET con pull-up (latch desde el arranque). LIMIT: 10k a GND + PWM (IO6) por 1k + 10 µF:
    V_LIMIT = (V_PWM + 80 µA·1k)·10/11 → 0,07–3,07 V (0,35–15 A); ESP32 sin arrancar → 0,8 V = 4 A.
    El pin LIMIT inyecta siempre 80 µA (datasheet INA301): por eso no vale un RC de alta impedancia.
  - ERC del proyecto completo: 0 errores; 2 avisos intencionados (VSS del UCC5304 en la masa flotante MOS_S).
  - Netlist verificada pin a pin: 266 pines.

### Pendiente antes del layout
- ~~Huellas propias Faston y relé~~ **Hechas** (librería `WanptekWifiBridge.pretty`, generador `tools/gen_fp.py`):
  - `Faston_6.3mm_Xucheng_EST026` (J5, J6; LCSC C52878, plano WI05-1-028 A3): 2 patillas 1,25×0,8 mm a 5,05 mm,
    taladro Ø1,7, pad Ø3,5. Los TE 726386-2 (C305817) y similares se descartaron: piden PCB de 2,36–3,18 mm.
  - `Relay_SPST-NO_SongChuan_832A-1A` (K1): taladrado "PC Board Layout 832A" reflejado a vista superior;
    contactos Ø2,1 (pad 4 mm), bobina Ø1,1. **Alto del relé: 20,4 mm** → comprobar hueco dentro de la fuente.
- Verificar la del **shunt** (provisional BVR4026) y la **PG-TDSON-8** de Q1/Q2 (provisional TDSON-8-1).
- Referencias elegidas en LCSC (2026-11-13, datasheet y stock comprobados):
  | Ref | Pieza | LCSC | Notas |
  |---|---|---|---|
  | L1 | DDY SFE4030A-3R9M-F-HF | C22464072 | 3,9 µH, Isat 3 A, 2,1 A, 74 mΩ. Huella propia `L_DDY_SFE4030A` (pads 1,4×3,5 a ±1,4 mm, = EasyEDA) |
  | F1 | RUILON SMD1812P075TF/33 | C20997 | 0,75 A hold, 33 V. Descartado C20996 (13,2 V) |
  | FB1 | TDK MPZ2012S601AT000 | C21519 | 600 Ω @100 MHz, 2 A, 100 mΩ |
  | J1 | JST B2B-XH-A | C158012 | 12 V del raíl USB |
  | J5, J6 | Xucheng EST026 | C52878 | Faston 6,3 mm |
- J4 (VSGDR): **tira hembra 1×5 2,54 mm** soldada en nuestra placa, enchufada directamente en los pines del display
  (placas en paralelo, decidido 2026-11-13). Solo conexión eléctrica: la placa se fija con 2× M3 + separadores
  (chasis o tornillos del display) y los cables de potencia con brida. Verificar en el layout el orden de pines según
  la cara de montaje (si se invierte: G sigue en el centro y las 1 kΩ protegen el cruce S/D). Componentes altos
  (relé 20,4 mm, MEJ1) en la cara opuesta al display.
- **Caja metálica → ESP32-S3-WROOM-1U-N8** (u.FL / IPEX MHF I) con antena externa: latiguillo u.FL→SMA de panel
  (taladro en la caja) o antena adhesiva en una zona de plástico (¿frontal?). Huella `RF_Module:ESP32-S3-WROOM-1U`,
  mismo pinout que el WROOM-1 (41 pads comparados en posición relativa: idénticos). Decidido 2026-11-13.
- **Fijación:** atornillar a la placa del display no es factible → 3 agujeros de 3,2 mm (H1–H3) para soportes de
  nailon adhesivos o a presión (contra la parte trasera del frontal/display o el chasis). J4 solo hace la conexión
  eléctrica. Brida para los cables de potencia. Hueco disponible: medir con los componentes ya colocados.
- `easyeda2kicad` instalado en `hardware/.venv` (uso: `.venv/Scripts/python -m easyeda2kicad --lcsc_id Cxxxx --footprint
  --output <carpeta temporal>`), solo para contrastar huellas; las del proyecto salen de los planos.
- Comprobar la SOA de los BSC028N06NS (antes BSC014N06NS) en el encendido lento con carga capacitiva (R13 ajustable).
- Medir el raíl de 12 V con salida ON, carga y móvil cargando (MEJ1: entrada 10,8–13,2 V).

## Layout (iniciado 2026-11-13)
- `tools/gen_pcb.py` (se ejecuta con el Python de KiCad: `"C:\Program Files\KiCad\10.0\bin\python.exe" gen_pcb.py`)
  crea/actualiza `WanptekWifiBridge.kicad_pcb` desde la netlist: huellas enlazadas a sus símbolos (paridad con el
  esquemático: 0 diferencias), nets, campos MPN/LCSC/Nota. **Sin `--nuevo` conserva las posiciones** que se muevan a
  mano en KiCad y solo coloca las huellas nuevas; con `--nuevo` rehace la colocación inicial.
- Contorno PROVISIONAL **62×95 mm**, 2 capas (cobre de 2 oz a definir en el apilado al pedir la placa), alineado con
  la esquina superior izquierda de la placa del display (foto `hardware/IMG_4932.jpeg`). Display **79×103,5 mm (medido)**;
  escala de la foto ~15,7 px/mm. Sus JST blancos (con cables) empiezan en x ≈ 70,7 mm → no pasar de ~68 mm de ancho.
  Hay margen para crecer hasta ~68×103 mm si hace falta sitio.
  Nuestra placa queda ~11 mm sobre la del display (tira hembra + plástico del macho): las patillas de encoders,
  USB frontal y displays (1–2 mm) no molestan.
- **J4 en la cara inferior** con el pin V en (18,5; 36) y V-S-G-D-R de izquierda a derecha vista desde dentro de la
  fuente (lo calcula `place_j4()` y se comprueba pin a pin).
- Antena: frontal de plástico; hueco de 10–12 mm entre LEDs y botones → antena FPC estrecha con latiguillo u.FL.
  Ojo: queda a pocos mm del plano de masa de la placa del display (puede desintonizarse): probar el alcance.
- Reglas (en el .kicad_pro): margen 0,15 mm, pista mín. 0,15, taladro mín. 0,2 (vías térmicas del ESP32), borde 0,3.
  Clases de red: **Potencia** (PWR_IN, RELE_OUT, MOS_IN, VOUT, MOS_S: pista 3 mm, margen 0,5), **Alimentacion**
  (+12V, +3V3, VBUS, VIN_BUCK, SW, VDD_ISO: 0,6 mm / 0,15), **Kelvin** (SENSE_P/N: 0,25 mm).
- `kicad-cli` (10.0.7) **no aplica el .kicad_dru**: se evitó la regla personalizada con R25 (10 Ω entre VOUT y el VBUS
  del INA229), que deja el pin en una red de clase por defecto.
- Colocación de bloques (2026-11-13): arriba USB-C (borde superior), ESP32-1U y pulsadores; centro alimentación (izq.),
  J4 (cara inf.) y MEJ1 (dcha.); abajo camino de potencia J5 → K1 (esquina inf. izq.) → RS1 → Q1/Q2 → J6 (borde
  inferior, hacia los bornes); INA229/INA301 bajo el shunt (pads de sense hacia abajo); UCC5304 sobre Q1/Q2.
  Agujeros H1 (40;7), H2 (3,5;50), H3 (35;92): verificar que caen en zonas lisas de la placa del display.
- **Todos los componentes colocados** (2026-11-13): desacoplos junto a sus pines, cadena de 12 V en orden
  (J1 → F1 → D1 → FB1 → D2) arriba a la izquierda, buck + 3V3 debajo, USBLC6 y CC entre el USB-C y el módulo
  (módulo bajado 3 mm), red de puerta entre UCC5304 y Q1/Q2, MEJ1 con carga mínima/zéner/desacoplo bajo él,
  INA229/INA301 y su red de umbral bajo el shunt, driver del relé a la derecha de la parte estrecha del relé,
  TVS con el cátodo hacia su drenador. DRC: 0 solapes de recinto, 0 diferencias con el esquemático.
  Pendiente: limpiar serigrafía, medir el hueco real (alturas: relé 20,4 mm, MEJ1 12,5 mm, C1 5,4 mm) y rutar.
- **Modelos 3D** (2026-11-13), todos en `WanptekWifiBridge/3d/` con rutas `${KIPRJMOD}` (proyecto autocontenido):
  - De EasyEDA (`easyeda2kicad --3d`), alineados con `tools/align3d.py` comparando pads (giro + traslación;
    residuo ≤ 0,02 mm salvo el fusible, 0,29 mm por tamaño de pad, simétrico): USB-C (C165948), MEJ1 (C185051,
    es el MEJ1D: muestra un pin 6 de más), fusible 1812 (C20997), MOSFET PG-TDSON-8 (C113391, alineado solo con
    pines 1-4), ESP32-S3-WROOM-1U (C2980297, 41 pads), Faston EST026 (C52878). Resultado en `tools/models3d.json`.
  - Bloques VRML propios (`tools/gen_wrl.py`) con cotas de datasheet: relé 832A (T de 27,5×32,2×20,4), bobina
    SFE4030A (4×4×3), shunt 4026 (10,2×6,6×1). **Los VRML no salen en la exportación STEP.**
  - Sin modelo (normal): agujeros de montaje y puntos de prueba.
- USB-C movido a y = 3,65 mm: la boca queda a ras del borde superior (el 3D mostró que quedaba 1,7 mm dentro y la
  carcasa del cable chocaría con la placa).

## Decisión del 2026-11-13 (tarde): corte en el NEGATIVO
- Motivo: el MEJ1 (1 W, 5,2 kV, 8–10 €, 12,5 mm de alto) solo servía para la alimentación flotante de la puerta,
  necesaria por cortar en el positivo. Medido: **sin continuidad entre el borne negro y la caja/tierra** (fuente
  flotante) y la placa solo se conecta por USB para programar → no hay lazo que rodee un corte en el negativo.
  MOSFET en el negativo, **en antiserie** (bloquean en los dos sentidos) y con **disparo por hardware** (sin esperar
  al firmware).
- Nueva arquitectura: positivo J5 → relé K1 → shunt RS1 → VOUT → J6 (borne +); negativo J7 (PGND) → Q1 ⟷ Q2
  (surtidores unidos MOS_S, < 0,7 V sobre PGND) → OUT_N → J8 (borne −). Puerta referida a GND, driver UCC27511A
  alimentado de +12V por RC (10 Ω + 1 µF + 100 nF); R_on 470 Ω en OUTH, R_off 22 Ω en OUTL (sin diodo).
  TVS SMBJ33A en VOUT y en OUT_N (este además limita OUT_N a −0,7 V para que MOS_S no baje y encienda los MOSFET).
  PGND (10 A) y GND (señal) unidos solo en NT1 (NetTie junto a J7).
- Eliminados: MEJ1 (PS1), UCC5304, zéner, carga mínima 1k2, D9 y condensadores asociados. Los símbolos UCC5304 y
  MEJ1S1212SC siguen en la librería propia, sin usar. Placa con 4 Faston (J5, J6, J7, J8): se intercala en el
  cable rojo **y en el negro**.
- Limitaciones: al programar por USB, GND queda a tierra a través del PC → no probar entonces cargas unidas a
  tierra (osciloscopio). VOUT se mide respecto a GND: con salida activa el borne − está ~29 mV por encima a 10 A
  (compensar en firmware).
- PCB: columna derecha J7 → NT1 → Q1/Q2 (apilados, surtidores enfrentados) → J8; J6 y J8 juntos en el borde
  inferior. `gen_pcb.py --recolocar REF,...` recoloca solo las piezas indicadas. ERC 0/0, paridad 0, sin solapes.
- **Reorganización (2026-11-13):** relé a la DERECHA (zona con más altura libre dentro de la fuente), girado 180°
  (NO a la izquierda hacia el shunt, bobina arriba con su driver encima, parte ancha abajo a la derecha). Columna
  izquierda: J7 → NT1 → Q1/Q2 → D8 → J8, con J6 al lado; shunt bajo los INA; driver UCC27511A y AND entre los
  MOSFET y los INA; J5 (+ entrada) arriba a la derecha. Bloque de potencia subido al hueco central.
  **Placa 62×90 mm** (antes 62×95): el alto lo fija J4 (36 mm del borde del display) + el relé (32,2 mm); el ancho,
  el relé (27,5) + la columna izquierda. Soportes: H1 (40;7), H2 (30;46), H3 (4;86,5) — comprobar sobre el display.
- **Serigrafía:** `gen_pcb.py --serigrafia` coloca las referencias (0,8 mm, horizontales) en la primera posición
  libre alrededor de cada pieza (sin pisar pads, recintos ni otras referencias); excepciones en `REF_OVERRIDE`.
  Agujeros y NetTie sin referencia. DRC: 0 solapes de serigrafía; solo 2 avisos de las líneas del USB-C en el borde
  (conector a ras, KiCad las recorta).
- Script: el contorno se redibuja siempre con W×H; borrarlo antes de procesar las huellas rompía los tipos de SWIG
  (se hace justo antes de guardar).

## Rutado (iniciado 2026-11-13)
- `tools/route_pcb.py` (Python de KiCad) rehace SOLO lo suyo: zonas `auto:*` y pistas/vías **bloqueadas**; lo no
  bloqueado (rutado a mano en KiCad o por autorrutador) se conserva. Rellena zonas y guarda. Idempotente.
  `tools/_dump.py REF,REF` lista pads (posición relativa a la placa, tamaño, red) para planificar.
- Cambios de colocación para poder rutar (en `PLACE`): **D7 girado 180°** (PGND junto al PGND de D8, VOUT sobre J6);
  **R13 (OUTH, 470 Ω) arriba y R14 (OUTL, 22 Ω) abajo**, a la izquierda de U6 con el lado GATE en x 11,17;
  **R15** horizontal (GATE dcha., MOS_S izq.); **U4 y U5 girados 180°** (sense abajo a la izq.) y U5 a x 29,5.
- Hecho (DRC 0 errores de cobre, paridad 0):
  1. Potencia como **zonas por red en ambas caras** (Faston y relé con radios térmicos de 1 mm, SMD conexión
     completa, margen 0,5): PWR_IN (franja derecha J5→K1), RELE_OUT (K1 NO→RS1), VOUT (RS1→J6/D7), PGND (J7→NT1→Q1),
     MOS_S (solo cara sup., Q1↔Q2 + lengüeta a R15), OUT_N (Q2→D8→J8). Vías de unión 0,8/0,4.
  2. PGND: isla de las TVS (D7/D8) unida por la cara inferior con un brazo (x 10,4–13) hasta J7/Q1. GND de señal
     en ambas caras **solo fuera de la zona de potencia** (sin dedos entre redes de 30 V ni cobre bajo el shunt);
     unión PGND–GND solo en NT1.
  3. Kelvin: SENSE_N/SENSE_P desde los pads 3/2 de RS1 en pareja (0,7 mm) a U4 (pines 9/10) y U5 (7/8);
     SENSE_N salta SENSE_P por la cara inferior con 2 vías (26,2; 75,6–77).
  4. Puerta: OUTH/OUTL→R13/R14→nodo GATE (x 11,17)→Q1; Q2 por una vía y pista inferior bajo los surtidores.
  5. Buck: C4 bajo U1 (lazo VIN–GND mínimo), SW 1,2 mm a L1, BST por encima, FB a la salida de L1, salida 1 mm
     a C6/C7/C8, vías de GND junto a cada condensador.
- Autorrutador descartado por el usuario (prefiere rutado por bloques; él remata las zonas difíciles).
- Bloques añadidos (2026-11-13, tarde), todos en `route_pcb.py`:
  6. **USB:** U3 girado 90° (D+ pin 6→1, D− pin 4→3 en línea, como recomienda ST); R5/R6 intercambiados (CC1 a la
     dcha., CC2 a la izq.). D+ A6/B6 unidos bajo los pads, D− A7/B7 por encima (bajo el cuerpo del conector).
     El par baja por la cara inferior bajo el módulo y sube con vías tapadas junto a los pines 13/14 (el cambio de
     cara deshace el cruce). VBUS por vías y cara inferior a C13 y a D4. Blindaje → R7/C12, carcasas unidas abajo.
  7. **12 V:** J1→F1→(D1)→FB1→D2; +12V a C2/C1/TP1 por el borde izq., a R26 y al relé (D11, bobina A1). El tramo
     este (y 43,6) va por la **cara inferior** para dejar libre en la superior el paso norte-sur de las señales.
     Driver del relé (Q3/R23/R24/D11) rutado. TP2 (VIN_BUCK) y TP3 (+3V3) rutados.
  8. **Módulo, lado izq.:** espina 3V3 en x 35,5 (C9/C10/R2 → raíl del buck); EN → R2/C11 → SW1 (por abajo);
     BOOT → R3 → SW2 (por debajo del módulo). Pines 4–12 con vía junto al pad (x 39,75) → cara inferior.
     MS_TX/RX/RST: bus inferior (carriles x 30,0/30,4/30,8) → R8–R10. **R8–R10 giradas** (VSG arriba hacia J4) y
     **TP5/TP6 recolocados** (TP5 a la izq. de R8, TP6 entre R9 y R10). RELE_ON por abajo hasta R23.
  9. **UART0 → J3** por la cara inferior junto al borde derecho. **LED de estado** (R4/D6, D6 girado) y LED de 3V3.
  10. VDD_DRV (U6/C15/C16/R26) y DRV_IN (U7→U6, por abajo).
  11. **Zona de medida/driver (2026-11-15, opción A del SPI = se mantiene IOMUX FSPI):**
     - Colocación: **U4 a 270° en (22,5; 72,6)** (SPI arriba, sense/VBUS/GND/3V3 abajo; Kelvin directo a los pines
       9/10); C14 (19,6; 73,6), R25 (20,35; 77,2); R11/R12 al oeste (17,0; 66,6 / 68,4); bolsa este bajo el SPI:
       R21 (33,4; 67,6), R22 (35,0; 67,6), C21 (36,6; 68,6), R20 (28,7; 70,0), C22 (30,6; 70,0); en torno a U7:
       C20 (29,2; 57,55), R17 encima (25,3; 55,9), R18/R19 debajo (26,6 / 29,7; 61,6). **R4/D6 entre el módulo y
       J3** (55,5 / 58,6; 37,0) y **J3 bajado a y 41,0**. **R3 (pull-up de BOOT) a (40,6; 13,3)**: en el borde
       derecho no le llegaba 3V3.
     - Pines 4–8 del módulo: vía junto al pad → carriles por debajo del módulo → suben escalonados al **pasillo
       superior x 32,2–37,2** (O→E: OCP_ALERT, OCP_RESET, PWM, GATE_EN, OCP_IOUT, SCK, MISO, INA_ALERT, MOSI, CS).
       RELE_ON gira al este por debajo hasta R23.
     - SPI: **CS y MOSI saltan por la cara inferior** justo bajo el módulo (4 vías) para llegar en el orden de U4;
       tramo horizontal en y 63,9–65,7 y abanico a 1 mm de paso hasta los pads. INA_ALERT e INA_CS bajan por vía a
       R11/R12. OCP_ALERT, OCP_RESET, PWM y OCP_IOUT cruzan bajo el tramo horizontal (saltos de 2 vías).
     - 3V3 de la zona: desde la pista de TP3 por la cara inferior (x 15,5) → R11/R12/C14/U4 y rama a U7/C20/R18/
       R19; por debajo de U4/U5 hasta U5 y C21.
     - **Cosido de GND automático** (`stitch_gnd()` en `route_pcb.py`): vías de 0,6/0,3 en rejilla de 4 mm solo
       donde caben enteras en el relleno GND de las dos caras (fuera del módulo); más vías fijas en las islas de
       NT1, C10, C8 y el lado derecho del módulo. C11 con conexión sólida al plano.
- **Cambios de esquemático (todos lógicamente equivalentes; el firmware debe usar el mapa nuevo):**
  - OCP_IOUT: IO1 (pin 39) → **IO9 (pin 17, ADC1_CH8)**, junto al SPI. Sigue en ADC1 (válido con Wi-Fi).
  - **GATE_EN ↔ RELE_ON: GATE_EN = IO5 (pin 5), RELE_ON = IO4 (pin 4)** (orden de carriles bajo el módulo).
  - **U7 (AND): pin 1 = GATE_EN, pin 2 = OCP_ALERT** (entradas intercambiadas: ALERT baja por fuera y sigue a U5).

- **Ajustes tras la revisión del usuario (2026-11-15):**
  - **Sin esquinas de 90°:** `chamfer()` en `route_pcb.py` sustituye toda esquina de 90° o aguda (dos tramos de la
    misma red y capa, fuera de pads/vías) por un chaflán a 45° (retranqueo 0,5 mm + ancho de pista). Las uniones en T
    se dejan. Comprobación: `tools/_corners.py` (debe dar 0 esquinas <= 134°).
  - **Placa 63 × 91 mm con esquinas de R 3 mm** (`W`, `H`, `R_ESQ` en `gen_pcb.py`); crece 1 mm a la dcha. y abajo,
    así J4 y los agujeros no se mueven respecto al display y el cuerpo del relé queda dentro de la esquina redondeada.
  - **Etiquetas de serigrafía** (`LABELS` en `gen_pcb.py`, se redibujan siempre): +IN (J5), -IN (J7), +OUT (J6),
    -OUT (J8); J1 GND/+12V; J3 TX/RX/G; V S G D R junto a J4 en las dos caras (+ "VSGDR" abajo); puntos de prueba
    +12V, VIN, 3V3, GND, S, D; RESET y BOOT. Texto mínimo 0,8 mm (regla de la placa).

## BOM / LCSC (2026-11-15)
- Códigos en la tabla `LCSC` de `tools/gen_sheets.py` (se añaden como campo a cada símbolo). Consulta en vivo del
  buscador de JLCPCB: `python tools/jlc_search.py [--basic] "búsqueda" | Cxxxx` (Basic/Extended, stock, encapsulado).
- BOM: `"C:\Program Files\KiCad\10.0\bin\python.exe" tools/gen_bom.py` → `WanptekWifiBridge/fabricacion/BOM_JLCPCB.csv`
  (formato JLCPCB) y `BOM_detalle.csv` (con tipo y stock). 43 líneas: **23 Basic, 20 Extended**. Fuera del BOM:
  agujeros, NetTie, puntos de prueba y J3 (no montar).
- Basic: todas las R y C cerámicos (valores igualados a la pieza: C2/C3 10u/50V, C6/C7/C9 22u/25V, C11/C13/C15 1u/50V,
  C22 10u/25V), tántalo C8, SS34, B5819W, AO3400A, LEDs y pulsadores.
  - **LEDs:** solo hay Basic en 0603 rojo/blanco → **D5 rojo (C2286), D6 blanco (C2290); R4 1k → 100 Ω** (el blanco
    tiene Vf ~2,9 V y con 1k apenas luciría).
  - **Pulsadores: XKB TS-1187A-B-A-B (C318884, Basic)** en la huella TL3342: datasheet comprobado (A-B y C-D unidos,
    igual que las filas de la huella; su huella recomendada cae dentro de nuestros pads).
- Extended sin alternativa Basic: TVS (SMAJ15A, SMBJ33A), electrolítico C1, fusible, ferrita, bobina, CIs, módulo,
  MOSFET, shunt, relé y conectores.
- Correcciones: **U5 era C471062 = INA301A1 (20 V/V)**, no el A3 → ahora **INA301A3QDGKRQ1 (C2155855)**, versión Q1 con
  el mismo patillaje (el A3 normal no tiene stock). **Shunt CSS4J-4026K-2L00F (C2076167) es de 4 W** (no 6 W) y su huella
  BVR4026 queda verificada contra el plano de Bourns.
- **Problemas de stock en JLCPCB (2026-11-15):** **INA229 (C2846803) 0 unidades** en todas sus variantes (alternativa
  pin a pin: INA239, 16 bits, sin acumuladores de energía/carga, C2876522, 10 uds); relé 832A-1A-F-C (C28334409) 0 y no se vende en
  LCSC → **K1 = TE T9AS1D12-12 (C1524541, 691 uds)**, mismo taladrado (comprobado con el datasheet de TE, pág. 3); stock bajo en RS1 (65), L1 (709).

## Simplificación (2026-11-17)
Se quita lo prescindible:
- **Fuera el disparo por INA301**: U5 (INA301A3), U7 (74LVC1G08), C20, C21, C22, R19–R22. El corte rápido lo hace
  ahora el **ALERT del INA239** con una **AND de diodo**: GATE_EN → R18 10k → DRV_IN (IN del UCC27511A) y D9 (B5819W)
  de DRV_IN (ánodo) a INA_ALERT (cátodo). ALERT bajo → DRV_IN ≈ 0,3 V (< VIL ≈ 1 V) → MOSFET abiertos sin firmware.
  Tiempo ≈ 1 conversión (50–100 µs), ~100× más rápido que un corte por firmware con relé (~10 ms).
  **Firmware:** umbral en SOVL, ALATCH = 1, **no** activar CNVR en el pin ALERT (cada aviso de conversión abriría el
  corte); rearme leyendo DIAG_ALRT. IO6, IO7, IO9 e IO15 quedan libres.
- **Fuera D2 (SS34)**: la antiinversión la hacen D1 (TVS, conduce en inverso) + F1 (PTC); además el JST XH tiene guía.
- **FB1 → Sunlord GZ2012D601TF (C1017, Basic)**: 600 Ω, 500 mA (la entrada del buck consume ~0,25 A).
- **U4 → INA239AIDGSR (C2876522)**: el INA229 no tiene stock. Mismo patillaje y SPI; 16 bits (0,625 mA/LSB con
  ADCRANGE = 1), sin acumuladores de energía/carga (se integran en el firmware). Se mantiene el símbolo del INA229.
- Se mantienen el relé (redundancia ante MOSFET en corto), U3, C1 y las ayudas de desarrollo.
- PCB: R18 (25,2; 57,55) y D9 (27,8; 61,1, vertical) donde estaba U7; el cátodo de D9 baja por vía (29,2; 62,75) y va
  por la cara inferior hasta la vía de INA_ALERT (22,5; 67,0). Resultado: **68 componentes, 39 líneas de BOM
  (22 Basic, 17 Extended)**; antes 77 y 43 (20 Extended). DRC 0, paridad 0, ERC 0.

## Compra en la tienda LCSC y montaje a mano (2026-11-17)
Decidido: **PCB + stencil en JLCPCB, componentes de la tienda LCSC, soldadura propia** (sin montaje de JLCPCB, así que
no importa Basic/Extended, solo el stock de la tienda LCSC, que NO es el de JLCPCB). Cambios por stock en LCSC:
- C9 22 µF/25 V 0805: C45783 (0 uds) → **TDK C2012X5R1E226M (C338078)**.
- C11/C13/C15 1 µF/50 V 0603: C15849 (0 uds) → **Yageo CC0603KRX5R9BB105 (C128624)**.
- FB1: el Sunlord C1017 no se vende en LCSC → vuelve la **TDK MPZ2012S601AT000 (C21519)**, 2 A.
- **U4 vuelve al INA229AIDGSR** (20 bits, acumuladores de energía/carga en el chip): ni INA229 ni INA239 tienen stock
  en LCSC, así que se compra en **Mouser/DigiKey** y deja de mandar el stock de JLCPCB. El INA239 sigue siendo
  alternativa pin a pin (mismos registros SOVL/ALATCH/DIAG_ALRT para el disparo). Con el INA229: ADCRANGE = 1 →
  78,125 nV/LSB ≈ 39 µA/LSB.
- C4/C5/C10/C14/C16 100 nF/50 V 0603: C14663 (0 uds el 2026-11-18) → **Samsung CL10B104KB8NNNC (C1591)**.
- **U1 AP63203WU-7**: 0 uds en LCSC (backorder) → **Mouser/DigiKey**. U1 y U4 llevan el campo `Compra` en el esquemático.
- Para el pedido: `fabricacion/BOM_LCSC.csv` (`gen_bom.py [--placas N]`): una línea por código LCSC, texto único,
  sin U1/U4. No importar el BOM de KiCad: agrupa por valor y repite códigos (J5–J8, "22u/25V" 0805/1206).
- Coste estimado en LCSC con sus cantidades mínimas: ~40 $ para 1–2 placas (sin envío ni U1/U4).

## Compra en la UE: TME + DigiKey (2026-11-18)
Desde el 1-7-2026 la UE cobra 3 € por cada clasificación arancelaria en paquetes de menos de 150 € (pedido de LCSC
≈ 12-15 clasificaciones ≈ 40 €). Se pasa a **TME** (Polonia, sin aduana) y **DigiKey** (aranceles incluidos, envío
gratis desde ~50 €). `tools/bom_ue.py [--placas N]` (tras `gen_bom.py`) escribe `BOM_TME.csv`, `BOM_DigiKey.csv` y
`BOM_UE_detalle.csv` cambiando las marcas chinas por equivalentes (Yageo, Samsung, Littelfuse, Lite-On, E-Switch…).
Mouser bloquea las consultas automáticas; TME y DigiKey las limitan tras unas pocas: el stock definitivo lo da el
importador de BOM de cada tienda (DigiKey pide el código de pedido completo: BSC014N06NSATMA1, SMAJ15A-13-F…).
- L1 → **Coilcraft XGL4030-472MEC (4,7 µH)**: la Würth 7443844030039 no está en DigiKey y Coilcraft no tiene 3,9 µH.
  Con 12 → 3,3 V a 1,1 MHz el rizado baja a ~0,46 A (con 3,9 µH, ~0,55 A); Isat 2,1 A frente a ~0,5 A de carga.
  Terminales 0,82×3,25 mm entre ±1,18 y ±2,0: dentro de los pads de la huella SFE4030A. El esquemático sigue
  con 3,9 µH (LCSC C22464072). Antes se había elegido la Würth:
  Würth WE-MXGI 7443844030039 (3,9 µH, Isat 3,2 A, 26 mΩ, 4,1×4,1×3,1): terminales de 1,25 mm separados
  1,6 mm, dentro de los pads 1,4×3,5 a ±1,4 mm de la huella SFE4030A. Válida sin tocar la placa.
- J2 → **GCT USB4105-GF-A** (el HRO no está en DigiKey). Huellas de KiCad comparadas: mismos pines, paso, pivotes
  (±2,89) y patas (±4,32); pads de señal del GCT 0,36 mm más hacia el cuerpo; ranuras traseras 0,6×1,2 (HRO) frente
  a 0,6×1,4 (GCT). **Huella propia `USB_C_Receptacle_HRO_TYPE-C-31-M-12_GCT_USB4105`** (gen_fp.py, desde la HRO de
  KiCad): pads de señal de -4,77 a -3,2 (no hasta -3,105, para dejar 0,25 mm a los taladros de los pivotes) y
  ranuras traseras 0,6×1,4. El puente de USB_DN sube a y = 6,3. Vale para los dos conectores. DRC 0, paridad 0.
  `gen_pcb.py --recargar REF` recarga una huella cambiada en la biblioteca sin perder su posición.
- J5–J8 → **TE 63824-1** (TME). Plano C-63824 rev. S2: patas 1,14–1,27 × 0,77–0,83 mm a 5,08 mm, 3,81 mm bajo
  placa de 1,57 mm (TE recomienda taladro redondo Ø1,40): entran en las ranuras 2,0×1,2 a 5,05 mm de la huella
  EST026 sin cambios.

## Todo en DigiKey: cambios por falta de stock (2026-11-18, tarde)
`tools/stock_dk.py` consulta la **API oficial de DigiKey** (Product Information v4; credenciales en las variables de
usuario `DIGIKEY_CLIENT_ID` / `DIGIKEY_CLIENT_SECRET`): `--bom` revisa `BOM_DigiKey_todo.csv`, `--buscar` busca con
stock. Por petición del usuario (un solo pedido), todo lo atrasado se cambió por piezas con stock:
- **U1 → AP63301WU-7** (el AP63203 fijo no tiene stock en DigiKey ni en TME hasta 2027). Mismo patillaje (1 FB,
  2 EN, 3 VIN, 4 GND, 5 SW, 6 BST), ajustable, 500 kHz y PWM forzado. Divisor según la tabla 1 de su hoja de datos:
  **R27 93,1k (3V3→FB), R28 30,1k (FB→GND), C17 56 pF C0G** en paralelo con R27 → VOUT = 0,8 × (1 + 93,1/30,1) = 3,27 V.
  En la placa: columna de 0603 encima de L1 (x 25, y 18,2/19,7/21,2), FB por el antiguo trazado de sentido.
  DRC 0, paridad 0. Solo había 3 unidades en DigiKey.
- **L1 → 4,7 µH** (tabla 1 a 500 kHz): DigiKey **Bourns SRN4026-4R7M** (Isat 1,4 A con −30 %, 48 mΩ; pico ≈ 0,6 +
  0,5 = 1,1 A), LCSC DDY SFE4030A-4R7M-F-HF (C5159670). Terminales SRN4026 1,35 × 3,6 mm: caben en la huella SFE4030A.
- **C9 → 22 µF 16 V 0805** (CL21A226KOQNNNE): va en 3V3; no hay 22 µF 25 V 0805 con stock.
- Mismo valor y encapsulado, otra marca: UMK316BBJ106ML-T (C2/C3), CC0603KRX7R9BB104 (100 nF), TMK316BBJ226ML-T
  (C6/C7), SMAJ15A-E3/61, SMBJ33A-E3/52, MPZ2012S601ATD25, Stackpole RMCF0603 (10k, 100R, 22R, 100k, 10R),
  UCC27511ADBVT.
- **U4 se queda en INA229** (decisión del usuario: no se cambia a INA239, de 16 bits). Sin stock en DigiKey, TME ni
  LCSC: se compra aparte (Mouser) y `bom_ue.py` lo saca del pedido de DigiKey.
- **Q1/Q2 → Infineon BSC028N06NS** (LCSC C148250, DigiKey 2,06 € frente a 3,05 €): mismo PG-TDSON-8 y mismo umbral
  VGS(th) 2,1–3,3 V (el encendido lento con R13 no cambia), Qg 49 nC, 175 °C. 2,8 mΩ máx.: ~0,28 W cada uno a 10 A
  (antes ~0,15 W). Descartado el BSC027N06LS5 (1,62 €): es de nivel lógico (umbral desde 1,1 V), más sensible al ruido.
- **Relé K1: se queda el TE T9AS1D12-12** (6,16 € en DigiKey). Alternativas baratas revisadas y descartadas como
  sustitutos directos: CIT J115F2E (2 €) tiene las mismas posiciones de pines (NO/COM y bobina a 12,8 mm), pero el
  cuerpo es rectangular de 27×32 mm y lleva lengüetas Faston arriba (20 + 8,5 = 28,5 mm de alto en la versión baja).
  Same Sky PR23 (2,48 €, 20 mm de alto) coincide en NO/COM/bobina, pero tiene una segunda pata de COM sin taladro en
  la huella y el cuerpo también es rectangular. Bajo las esquinas que deja libres la T del T9A solo hay vías y pistas.

## Abaratado (2026-11-18, noche): de ~85 € + Mouser a ~50 € para 2 placas, TODO en DigiKey
Decidido por el usuario (proveedor único **DigiKey**; descartados el ESP32-C3 y el montaje de JLCPCB). Respaldo previo
en `hardware/_respaldo_antes_abaratar/`. ERC 0/0, netlist 226 pines, DRC 0 errores (2 avisos conocidos del USB-C), paridad 0.
- **Relé K1 eliminado** (con Q3, D11, R23, R24 y la red RELE_ON; IO4 queda libre). J5 va al shunt por la zona
  **PWR_IN** (red global), que ocupa la franja derecha y el hueco del relé. Ya no hay redundancia ante un MOSFET en corto:
  queda el OFF de la fuente por Modbus.
- **U4 INA229 → INA226AIDGSR** (I²C, 16 bits, mismo VSSOP-10 y mismos pines 3 y 6-10). A0/A1 a GND → **0x40**.
  **IO12 = SCL, IO13 = SDA** (antes SCK/MISO, mismas pistas), IO10/IO11 libres. Pull-ups R12 (SDA) y R19 (SCL) 4k7.
  Firmware: shunt 2,5 µV/LSB = 1,25 mA/LSB; disparo con **SOL + LEN (latch)** en Mask/Enable, umbral en Alert
  Limit, AVG = 1 y CT = 140 µs; rearme leyendo Mask/Enable. VBUS máx. 36 V (la fuente da 31 V).
- **Driver UCC27511A → discreto**: Q4 BSS138 (DRV_IN → DRV_N, pull-up R16 10k a VDD_DRV), Q5 BSS138 (DRV_N → descarga
  la puerta por R14 22 Ω), **R13 4k7** de VDD_DRV a la puerta (encendido suave ~100 µs, 2,5 mA en reposo apagado),
  **R15 100k** (VGS ≈ 11,5 V). C16 eliminado. Sin ESP32 o con ALERT, Q5 conduce → corte abierto.
- **Q1/Q2 → BSC034N06NS** (3,4 mΩ, mismo PG-TDSON-8 y umbral; ~0,35 W cada uno a 10 A).
- **RS1 → Bourns CRE2512-FZ-R002E-3** (2512, 3 W, ±50 ppm). Huella propia `R_Shunt_2512_Kelvin_Bourns_CRE2512`
  (gen_fp.py): pads 3,1×4,0 a ±2,2 mm del datasheet y tomas Kelvin de 0,5 mm bajo la esquina interior de cada pad,
  unidas con cobre de la huella (net tie "1, 2" / "3, 4"), a 0,65 mm del pad para cumplir el margen de 0,5 mm.
  RS1 en (27,2; 83,0).
- **C8** tántalo 100 µF → 22 µF 1206 cerámico. **D6** blanco → rojo y **R4** 100 Ω → 1k.
- **Sin montar** (huella conservada, Nota "No montar"): SW1/SW2 (el USB nativo entra solo en modo de programación),
  U3 USBLC6 (USB interno), D1 SMAJ15A (queda F1).
- **U1 → AP63300WU-7** (mismo chip y divisor que el AP63301, PFM con poca carga): el AP63301 tenía 0 de stock en DigiKey.
- `bom_ue.py`: todas las líneas van a DigiKey (34). 1 µF → TDK C1608X5R1H105M080AB, J1 → B2B-XH-A.

## Placa compactada: 63 × 91 → 63 × 72,5 mm (2026-11-18, noche)
Respaldo previo en `hardware/_respaldo_antes_encoger/` (gen_pcb.py, route_pcb.py y .kicad_pcb). DRC 0 errores (2 avisos
conocidos del USB-C), paridad 0, 0 esquinas de 90°.
- Se mantienen la columna J7 → NT1 → Q1/Q2 (con R15 y la puerta) y el driver. Nueva **fila inferior** (de izq. a dcha.):
  **J8** (14,2; 67,0) · **D8** (19,2; 67,4) · **D7** (24,8; 67,4) · **J6** (32,5; 67,4) · **RS1** (42,0; 69,6) ·
  **J5** (49,0; 67,4). Las cuatro Faston quedan en el borde inferior; J7 sigue a la izquierda (y 48).
- D8/D7 verticales con el ánodo (PGND) arriba: 4 vías de 0,8 bajan a una **franja PGND en la cara inferior**
  (y 60,8-64,1) que sale del bloque PGND de J7/Q1 por debajo del driver.
- **U4** (37,3; 59,2) con C14, R25 (vertical, VBUS → pad superior de J6) y las Kelvin con la misma geometría relativa
  que antes. **I2C** con nuevo pasillo a 1,3 mm (x 35,0 / 36,3 / 37,6) y horizontales a 1 mm (y 40,6 / 41,6 / 42,6).
  **Pull-ups** R11/R12/R19 al este del pasillo (40,5; 46,0-49,2); SDA y SCL saltan por la cara inferior.
- **GATE_EN** ya no baja por la cara inferior: va por arriba (x 34 → y 54,9 → R17/R18). La rama de **ALERT** hacia D9
  va por la cara inferior (vía en (37,6; 53,5) → y 53,5 → x 30,4 → vía (29,4; 62,4)).
- +3V3 de U4: cara inferior desde x 15,5 (y 57,3) → vía (29,6; 57,3) → C14. Rama norte (y 43,6) a los pull-ups.
- Planos GND distintos por cara (`GND_POLY_F` / `GND_POLY_B`). **H3 movido a (58,5; 66,5)**: hay que comprobar que cae
  en una zona lisa del display (igual que H1 y H2).

## Estado para retomar (2026-11-18)
**Compra:** pedido único en DigiKey con `WanptekWifiBridge/fabricacion/BOM_DigiKey_todo.csv`
(`tools/bom_ue.py --placas 2`, tras `gen_bom.py --sin-red`). Stock comprobado con `tools/stock_dk.py --bom`: las 34
líneas con stock, ~50 € (precio del primer tramo). DigiKey cobra los aranceles al pagar (comprobarlo en el último paso).
Pendiente: revisión del usuario en KiCad de la zona del driver discreto (Q4/Q5/R16), del shunt 2512 y de la zona PWR_IN.
Placa ya compactada a 63 × 72,5 mm (ver la sección anterior): revisar en KiCad la fila inferior y medir H1-H3 sobre el display.

### Estado del diseño (2026-11-17)
**Rutado COMPLETO** (placa 63 × 91 mm hasta el 2026-11-18, ahora 63 × 72,5 mm, esquinas redondeadas, pistas solo a 45°, etiquetas). DRC: 0 errores,
0 conexiones pendientes, paridad 0; solo los 2 avisos conocidos de serigrafía del USB-C en el borde. Esquemático regenerado (ERC 0/0).
Pendiente de medir por el usuario: altura disponible (relé 20,4 mm) y que H1–H3 caigan en zonas lisas del display.

**Flujo de trabajo (todo por script; Claude edita y verifica, el usuario revisa en KiCad):**
- `hardware/tools/gen_lib.py` → símbolos propios · `gen_fp.py` → huellas propias · `gen_wrl.py` → modelos VRML.
- `hardware/tools/gen_sheets.py` → regenera las hojas (**sobrescribe los .kicad_sch**) y verifica netlist + ERC.
- `"C:\Program Files\KiCad\10.0\bin\python.exe" hardware/tools/gen_pcb.py [--recolocar REF,...] [--serigrafia]`
  → sincroniza el PCB con el esquemático (respeta posiciones y pistas; `--nuevo` lo rehace todo y BORRARÍA el
  rutado). **Con pistas no usar `--nuevo`.** Tras recolocar piezas, volver a ejecutar `route_pcb.py`.
- `"C:\Program Files\KiCad\10.0\bin\python.exe" hardware/tools/route_pcb.py` → rutado manual por script.
- Verificar: `kicad-cli pcb drc --schematic-parity --severity-all`; para ver el cobre: `kicad-cli pcb export pdf
  -l F.Cu,Edge.Cuts,F.Fab --sp --mode-single --scale 0` y rasterizar con PyMuPDF (el render 3D tapa el cobre).
- Trampas conocidas: los heredoc de bash convierten `\n` de los literales Python en saltos reales (editar con
  la herramienta de edición); `kicad-cli` no aplica el `.kicad_dru`; en pcbnew **recoger listas antes de borrar**
  (borrar mientras se recorre `Tracks()`/`Zones()`/dibujos rompe SWIG).

**Siguiente:**
1. Revisión del usuario en KiCad (sobre todo el pasillo de señales, el abanico del SPI y el cosido de GND).
2. Comprobar en 3D alturas y holguras; medir el hueco real dentro de la fuente.
3. Antes de fabricar: DRC con las reglas del fabricante (2 oz en el apilado), Gerber + taladros + BOM/CPL (LCSC).
4. Firmware: mapa de GPIO actualizado (IO4 RELE_ON, IO5 GATE_EN, IO14 INA_ALERT = disparo del corte, SPI del
   INA229 por IOMUX en IO10–13). Ver "Simplificación (2026-11-17)" para la configuración obligatoria del ALERT.

## Firmware del ESP32: servidor MCP nativo (decidido 2026-11-26)

El ESP32 expone un **servidor MCP propio** (transporte Streamable HTTP, sin estado, respuestas JSON sin SSE),
para controlar la fuente desde un cliente de IA **sin instalar ni ejecutar nada en el PC**. Se descarta el
servidor MCP en Python en el PC.
- Endpoint `http://wanptek.local/mcp` (mDNS), métodos `initialize`, `tools/list`, `tools/call`.
- Autenticación: token Bearer configurado desde la web. Solo red local.
- Herramientas: `get_status`, `get_limits`, `set_output(v, i)`, `output_on` / `output_off`,
  `run_ramp`, `capture` (INA226).
- Seguridad: los límites máximos de V e I se fijan solo desde la web y el firmware recorta cualquier petición
  por encima. `output_on` va anotado como destructivo para que el cliente pida confirmación. Si no llega
  ninguna petición en N s durante una sesión, se apaga la salida. El corte hardware por el ALERT del INA226
  es independiente de todo esto.
- Compatibilidad: Claude Code conecta directo (`--transport http`). Hay que comprobar otros clientes, porque
  algunos exigen HTTPS público o un puente local.
