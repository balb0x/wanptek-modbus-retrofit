"""Rutado "a mano" por script (Python de KiCad: pcbnew): zonas de potencia, plano GND, puerta y Kelvin.

Uso:  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" route_pcb.py
  - Borra y rehace SOLO lo suyo: zonas cuyo nombre empieza por "auto:" y pistas/vías BLOQUEADAS.
    Lo que no esté bloqueado (p. ej. lo que devuelva el autorrutador o se rute a mano en KiCad) se conserva.
  - Rellena las zonas y guarda.
Coordenadas en mm relativas a la esquina superior izquierda de la placa (como PLACE en gen_pcb.py).
"""
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_pcb import OX, OY, PCB, W, H  # noqa: E402

F, B = pcbnew.F_Cu, pcbnew.B_Cu
EDGE = 0.6                       # retranqueo de las zonas respecto al borde (regla 0,3 + margen)

# ---------------------------------------------------------------- zonas de potencia (ambas caras salvo nota)
# Placa compactada (2026-11-18, H = 72,5): columna izquierda J7 -> Q1/Q2 como antes y fila inferior
# J8 | D8 | D7 | J6 | RS1 | J5. Las TVS tienen el ánodo (PGND) arriba, unido por vías a una franja PGND de la cara
# inferior que sale del bloque de J7/Q1.
# nombre, red, capas, polígono
POWER_ZONES = [
    # − : J7 -> NT1 -> drenador de Q1 (cara superior)
    ("PGND_F", "/Corte/PGND", (F,),
     [(EDGE, 43.3), (9.8, 43.3), (9.8, 50.0), (12.0, 50.0), (12.0, 53.0), (9.8, 53.0), (9.8, 59.9), (EDGE, 59.9)]),
    # cara inferior: bloque bajo J7/Q1 + franja hacia los ánodos de D8/D7 (por encima de J8, bajo el driver)
    ("PGND_B", "/Corte/PGND", (B,),
     [(EDGE, 43.3), (9.8, 43.3), (9.8, 50.0), (13.0, 50.0), (13.0, 60.8), (26.6, 60.8), (26.6, 64.1),
      (17.4, 64.1), (17.4, 62.2), (EDGE, 62.2)]),
    # surtidores unidos Q1 <-> Q2 (solo cara superior) + lengüeta hasta R15 pad 2
    ("MOS_S", "/Corte/MOS_S", (F,),
     [(3.6, 60.6), (7.05, 60.6), (7.05, 62.4), (10.0, 62.4), (10.0, 63.4), (8.4, 63.4), (8.4, 64.9),
      (4.95, 64.9), (4.95, 63.05), (3.6, 63.05)]),
    # drenador de Q2 -> J8 (borne −) -> cátodo de D8
    ("OUT_N_F", "/Corte/OUT_N", (F,),
     [(EDGE, 65.4), (9.4, 65.4), (9.4, 65.0), (12.2, 65.0), (12.2, 62.4), (16.6, 62.4), (16.6, 66.9),
      (21.4, 66.9), (21.4, H - EDGE), (EDGE, H - EDGE)]),
    ("OUT_N_B", "/Corte/OUT_N", (B,),
     [(EDGE, 65.2), (10.0, 65.2), (10.0, 64.6), (12.2, 64.6), (12.2, 62.7), (16.9, 62.7), (16.9, 66.9),
      (21.4, 66.9), (21.4, H - EDGE),
      (EDGE, H - EDGE)]),
    # cátodo de D7 -> J6 (borne +) -> RS1 pad 4 ; R25 (VBUS del INA226) toca el pad superior de J6
    ("VOUT_F", "VOUT", (F,),
     [(22.2, 66.9), (30.4, 66.9), (30.4, 63.0), (34.9, 63.0), (34.9, 67.4), (41.6, 67.4), (41.6, H - EDGE),
      (22.2, H - EDGE)]),
    ("VOUT_B", "VOUT", (B,),
     [(22.2, 64.6), (30.4, 64.6), (30.4, 63.4), (34.9, 63.4), (34.9, 66.0), (41.6, 66.0), (41.6, H - EDGE),
      (22.2, H - EDGE)]),
    # + : J5 -> RS1 pad 1 (la toma SENSE_P y su pista quedan fuera, al oeste)
    ("PWR_IN_F", "PWR_IN", (F,),
     [(42.3, 67.9), (43.5, 67.9), (43.5, 67.3), (46.2, 67.3), (46.2, 62.6), (53.0, 62.6), (53.0, H - EDGE),
      (42.3, H - EDGE)]),
    ("PWR_IN_B", "PWR_IN", (B,),
     [(42.3, 66.0), (46.2, 66.0), (46.2, 62.6), (53.0, 62.6), (53.0, H - EDGE), (42.3, H - EDGE)]),
]

# plano GND de señal: toda la placa salvo la zona de potencia (columna izquierda x < 14 desde y 42,8 y la fila
# inferior) -> sin dedos finos de GND entre redes de 30 V. En la cara inferior se aparta además de la franja PGND.
GND_POLY_F = [(EDGE, EDGE), (W - EDGE, EDGE), (W - EDGE, H - EDGE), (53.5, H - EDGE), (53.5, 61.9), (14.0, 61.9),
              (14.0, 42.8), (EDGE, 42.8)]
GND_POLY_B = [(EDGE, EDGE), (W - EDGE, EDGE), (W - EDGE, H - EDGE), (53.5, H - EDGE), (53.5, 62.0), (40.6, 62.0),
              (40.6, 65.4), (35.4, 65.4), (35.4, 62.0), (27.1, 62.0),
              (27.1, 60.3), (13.5, 60.3), (13.5, 42.8), (EDGE, 42.8)]

# vías de unión entre caras (Potencia: 0,8/0,4)
STITCH = {
    "/Corte/PGND": [(x, 54.2) for x in (2.2, 3.6, 5.0, 6.4, 7.8, 9.2)] + [(1.5, 56.5), (1.5, 58.5)]
                   # ánodos de D8 y D7: la vía toca el borde superior del pad y baja a la franja PGND inferior
                   + [(18.6, 63.7), (19.8, 63.7), (24.2, 63.7), (25.4, 63.7)],
    "/Corte/OUT_N": [(1.5, 66.5), (1.5, 68.0), (1.5, 69.5), (2.5, 71.1), (4.0, 71.1), (5.5, 71.1)]
                    + [(10.6, 70.9), (11.0, 66.5), (17.0, 71.1), (20.8, 71.1)],
    "VOUT": [(23.0, 71.1), (26.6, 71.1), (28.8, 68.0), (28.8, 70.6), (36.6, 69.0), (36.6, 71.0)],
    "PWR_IN": [(46.6, 70.9), (51.8, 70.9), (51.8, 63.4), (46.9, 63.4), (45.0, 67.9)],
}

# ---------------------------------------------------------------- pistas (red, capa, ancho, puntos)
TRACKS = [
    # --- driver de puerta discreto: R13 (4k7) de VDD_DRV a la puerta; Q5 descarga la puerta por R14 (22 Ω)
    ("/Corte/GATE_DIS", F, 0.4, [(14.56, 60.0), (12.83, 60.0)]),
    ("/Corte/VDD_DRV", F, 0.4, [(12.83, 57.6), (13.6, 57.6), (14.9, 56.3), (19.72, 56.3)]),
    # --- nodo de puerta: R13/R14/R15 en x 11,17 ; puerta de Q1 por arriba de la lengüeta MOS_S
    ("/Corte/GATE", F, 0.4, [(11.17, 57.6), (11.17, 62.9)]),
    ("/Corte/GATE", F, 0.4, [(7.91, 61.32), (11.17, 61.32)]),
    # puerta de Q2: sale a la izquierda, cruza por debajo (cara inferior) y vuelve junto a R15
    ("/Corte/GATE", F, 0.4, [(4.09, 64.18), (2.4, 64.3)]),
    ("/Corte/GATE", B, 0.4, [(2.4, 64.3), (9.2, 64.3)]),
    ("/Corte/GATE", F, 0.4, [(9.2, 64.3), (10.6, 64.3), (11.17, 63.73), (11.17, 62.9)]),
    # --- Kelvin desde las tomas del shunt 2512 (RS1 pad 3 = SENSE_N, pad 2 = SENSE_P), en pareja hasta U4
    ("SENSE_N", F, 0.25, [(41.1, 66.95), (41.1, 63.8), (37.8, 63.8), (37.8, 61.35)]),                 # U4 pin 9
    ("SENSE_P", F, 0.25, [(42.9, 66.95), (42.9, 62.9), (38.3, 62.9), (38.3, 61.35)]),                 # U4 pin 10
    # --- buck AP63301 (U1: 1 FB, 2 EN, 3 VIN, 4 GND, 5 SW, 6 BST): lazo de entrada C4 justo debajo de U1
    ("/Alimentación/VIN_BUCK", F, 0.6, [(17.85, 17.0), (17.85, 20.0), (17.6, 20.6), (17.6, 26.95), (18.86, 26.95)]),
    ("/Alimentación/VIN_BUCK", F, 0.6, [(18.86, 26.0), (18.86, 26.95)]),                    # EN = VIN
    ("/Alimentación/VIN_BUCK", F, 0.6, [(17.6, 26.95), (17.6, 27.97), (15.5, 27.97)]),      # C3 (10 µF)
    ("/Alimentación/VIN_BUCK", F, 0.6, [(18.72, 26.95), (18.72, 29.8)]),                   # C4 (100 nF)
    ("GND", F, 0.6, [(21.14, 26.95), (21.14, 29.0), (20.28, 29.8)]),
    # nodo SW corto y ancho; C5 (BST) por arriba
    ("/Alimentación/SW", F, 0.6, [(21.14, 26.0), (22.4, 26.0)]),
    ("/Alimentación/SW", F, 1.2, [(22.4, 26.0), (25.1, 26.0)]),
    ("/Alimentación/SW", F, 0.4, [(23.0, 22.72), (24.6, 22.72), (24.6, 25.6)]),
    ("/Alimentación/BST", F, 0.3, [(21.14, 25.05), (22.3, 25.05), (23.0, 24.35), (23.0, 24.28)]),
    # FB: pin 1 por encima de C5 hasta la columna del divisor (R27/C17/R28, lado izquierdo x 24,18);
    # el lado derecho de R27/C17 va al pad de salida de L1 (+3V3) y el de R28 a GND (zona y vía 25,5/17,5)
    ("/Alimentación/FB", F, 0.25, [(18.86, 25.05), (18.86, 21.95), (19.61, 21.2), (24.175, 21.2)]),
    ("/Alimentación/FB", F, 0.25, [(24.175, 21.2), (24.175, 18.2)]),
    ("+3V3", F, 0.25, [(25.825, 19.7), (25.825, 21.2), (27.15, 21.2), (27.9, 21.95), (27.9, 25.6)]),
    # salida 3V3: L1 -> C6 -> C7 -> C8 ; LED de 3V3 (R1)
    ("+3V3", F, 1.0, [(27.9, 28.47), (37.5, 28.47), (37.5, 28.54)]),
    ("+3V3", F, 0.4, [(30.5, 28.47), (30.68, 31.5)]),
] + [
    # ================= USB (bloque 6). Par D+/D− 0,25 mm (USB full speed: la impedancia no es crítica)
    # conector: D+ (A6/B6) unidos por debajo de los pads; D− (A7/B7) por encima, bajo el cuerpo del conector
    ("/ESP32-S3/USB_DP", F, 0.25, [(49.25, 7.69), (49.25, 9.0), (50.25, 9.0), (50.25, 7.69)]),
    ("/ESP32-S3/USB_DN", F, 0.25, [(49.75, 7.69), (49.75, 6.3), (50.75, 6.3), (50.75, 7.69)]),   # 6,3: libra los pads alargados de la huella HRO/GCT
    # a la USBLC6 (U3 girado 90°): D+ entra por el pin 6 y sale por el 1, D− entra por el 4 y sale por el 3
    ("/ESP32-S3/USB_DP", F, 0.25, [(49.25, 9.0), (49.25, 10.3), (49.05, 10.5), (49.05, 14.95)]),
    ("/ESP32-S3/USB_DN", F, 0.25, [(50.75, 7.69), (50.75, 10.0), (50.95, 10.2), (50.95, 14.95)]),
    # cara inferior: en diagonal y en vertical (x 43,5 / 44,1) bajo el módulo
    ("/ESP32-S3/USB_DP", B, 0.25, [(49.05, 14.95), (43.5, 20.5), (43.5, 33.1)]),
    ("/ESP32-S3/USB_DN", B, 0.25, [(50.95, 14.95), (50.95, 16.0), (44.1, 22.85), (44.1, 31.2)]),
    # de vuelta arriba (vías tapadas bajo el módulo): D− al pin 13 (IO19), D+ al pin 14 (IO20);
    # el cambio de cara deshace el cruce del par y deja libre el pasillo a la izquierda del módulo
    ("/ESP32-S3/USB_DP", F, 0.25, [(43.5, 33.1), (41.25, 33.1)]),
    ("/ESP32-S3/USB_DN", F, 0.25, [(44.1, 31.2), (42.6, 31.2), (41.97, 31.83), (41.25, 31.83)]),
    # CC: CC1 (A5) -> R5 a la dcha., CC2 (B5) -> R6 a la izq.
    ("/ESP32-S3/CC1", F, 0.25, [(51.25, 7.69), (51.25, 9.3), (53.68, 11.73), (53.68, 12.6)]),
    ("/ESP32-S3/CC2", F, 0.25, [(48.25, 7.69), (48.25, 10.5), (46.32, 12.43), (46.32, 12.6)]),
    # VBUS: pads A4/B9 y A9/B4 -> vías; U3 pin 5 -> vía entre D+ y D−; unión y reparto por la cara inferior
    ("VBUS", F, 0.5, [(47.55, 7.69), (47.55, 9.4)]),
    ("VBUS", F, 0.5, [(52.45, 7.69), (52.45, 9.4)]),
    ("VBUS", F, 0.4, [(50.0, 11.46), (50.0, 10.0)]),
    ("VBUS", B, 0.6, [(47.55, 9.4), (48.15, 10.0), (51.85, 10.0), (52.45, 9.4)]),
    ("VBUS", B, 0.6, [(52.45, 9.4), (53.2, 10.15), (56.5, 10.15), (57.22, 10.87), (57.22, 11.4)]),  # C13
    ("VBUS", F, 0.5, [(57.22, 11.4), (57.22, 12.6)]),
    ("VBUS", B, 0.6, [(47.55, 9.4), (46.2, 10.75), (23.6, 10.75), (22.3, 12.05), (22.3, 20.0)]),   # -> D4
    ("VBUS", F, 0.5, [(22.3, 20.0), (21.15, 20.0)]),
    # GND del conector y de la USBLC6
    ("GND", F, 0.4, [(46.75, 7.69), (46.75, 8.6), (45.9, 9.3)]),
    ("GND", F, 0.4, [(53.25, 7.69), (53.25, 8.6), (54.1, 9.2)]),
    ("GND", F, 0.4, [(50.0, 13.74), (50.0, 14.95)]),
    # blindaje: carcasa -> R7 (1 MΩ) y C12 (4n7) a GND; los dos lados de la carcasa unidos por debajo
    ("/ESP32-S3/USB_SH", F, 0.4, [(54.32, 2.6), (54.32, 6.78)]),
    ("/ESP32-S3/USB_SH", F, 0.4, [(54.32, 4.33), (59.5, 4.33)]),
    ("/ESP32-S3/USB_SH", F, 0.4, [(58.4, 4.33), (58.4, 8.28), (59.5, 8.28)]),
    ("/ESP32-S3/USB_SH", B, 0.4, [(45.68, 6.78), (45.68, 2.6), (54.32, 2.6)]),
] + [
    # ================= entrada de 12 V: J1 -> F1 -> (D1 TVS) -> FB1 -> +12V
    ("/Alimentación/+12V_ENT", F, 0.8, [(4.0, 10.0), (6.14, 12.14), (10.0, 12.14)]),
    ("/Alimentación/+12V_F", F, 0.8, [(10.0, 7.86), (12.6, 7.86), (12.6, 12.0), (14.5, 12.0)]),
    ("/Alimentación/+12V_F", F, 0.8, [(14.5, 12.0), (17.0, 12.0), (18.0, 11.06)]),
    ("+12V", F, 0.8, [(18.0, 8.94), (18.94, 8.0), (20.5, 8.0), (21.5, 9.0), (21.5, 12.0)]),
    # +12V: FB1 -> D3 (OR con VBUS hacia el buck) ; -> C2 -> C1 -> TP1 por el borde izquierdo
    ("+12V", F, 0.8, [(21.5, 12.0), (21.5, 16.4), (21.15, 17.0)]),
    ("+12V", F, 0.8, [(21.5, 14.0), (13.03, 14.0), (13.03, 17.0)]),
    ("+12V", F, 0.8, [(13.03, 17.0), (6.0, 17.0), (4.2, 18.8), (4.2, 19.0)]),
    ("+12V", F, 0.6, [(4.2, 19.0), (4.2, 40.3), (4.0, 41.0)]),
    # +12V hacia el driver de puerta (R26), por encima de la zona de potencia
    ("+12V", F, 0.6, [(4.0, 41.0), (5.3, 42.3), (17.0, 42.3)]),
    ("+12V", F, 0.6, [(17.0, 42.3), (17.0, 54.0), (18.0, 55.0), (19.67, 55.0)]),
    # puntos de prueba de VIN_BUCK (TP2) y +3V3 (TP3)
    ("/Alimentación/VIN_BUCK", F, 0.4, [(14.6, 28.0), (7.5, 35.1), (7.5, 41.0)]),
    ("+3V3", F, 0.4, [(29.0, 28.47), (29.0, 33.0), (13.0, 33.0), (11.0, 35.0), (11.0, 41.0)]),
] + [
    # ================= módulo, lado izquierdo: 3V3, EN y pulsadores
    # 3V3: pin 2 -> espina x 35,5 (C9, C10, R2) unida al raíl de salida del buck
    ("+3V3", F, 0.5, [(41.25, 17.86), (40.0, 17.86), (39.4, 17.25), (35.5, 17.25)]),
    ("+3V3", F, 0.5, [(35.5, 15.5), (35.5, 28.47)]),
    ("+3V3", F, 0.4, [(35.5, 15.5), (36.55, 15.5)]),
    ("+3V3", F, 0.4, [(35.5, 18.5), (36.72, 18.5)]),
    ("+3V3", F, 0.4, [(35.5, 21.0), (36.68, 21.0)]),
    # EN: pin 3 -> R2 -> C11 ; a SW1 (RESET) por debajo y vuelta arriba sobre SW2
    ("/ESP32-S3/EN", F, 0.25, [(41.25, 19.13), (40.0, 19.13), (39.0, 19.63), (39.0, 20.6), (38.32, 21.0),
                               (38.32, 21.95)]),
    ("/ESP32-S3/EN", F, 0.25, [(38.32, 21.95), (37.2, 23.07), (36.72, 23.5)]),
    ("GND", F, 0.4, [(38.28, 23.5), (38.28, 25.46)]),                     # C11 -> C8 (GND)
    ("/ESP32-S3/EN", B, 0.25, [(38.32, 21.95), (38.32, 13.6)]),
    ("/ESP32-S3/EN", F, 0.25, [(38.32, 13.6), (37.6, 13.0), (34.6, 10.0), (34.6, 8.0), (33.15, 6.9)]),
    ("/ESP32-S3/EN", F, 0.25, [(26.85, 6.9), (33.15, 6.9)]),            # las dos patas "2" de SW1
    # BOOT: pin 27 -> R3 (pull-up) ; por la cara inferior hasta SW2
    ("/ESP32-S3/BOOT", F, 0.25, [(58.75, 33.1), (59.5, 33.1), (60.0, 32.6), (60.0, 28.2)]),
    # R3 (pull-up de BOOT) arriba a la izq. del módulo: BOOT por vía al tramo inferior, 3V3 al pin 2
    ("/ESP32-S3/BOOT", F, 0.25, [(40.6, 12.47), (40.6, 11.7)]),
    ("/ESP32-S3/BOOT", B, 0.25, [(40.6, 11.7), (40.6, 12.6)]),
    ("+3V3", F, 0.4, [(40.6, 14.12), (40.6, 14.5), (39.6, 15.5), (39.6, 17.05), (39.4, 17.25)]),
    ("GND", F, 0.4, [(37.5, 25.53), (37.5, 26.95)]),                     # C8 (GND) a vía
    ("/ESP32-S3/BOOT", B, 0.25, [(60.0, 28.2), (56.0, 28.2), (56.0, 13.2), (55.4, 12.6), (35.4, 12.6), (34.8, 13.2)]),
    # ================= UART0 de depuración (pines 37 TXD0 / 36 RXD0) -> J3, por la cara inferior junto al borde
    ("/ESP32-S3/TXD0", F, 0.25, [(58.75, 20.4), (60.75, 20.4)]),
    ("/ESP32-S3/RXD0", F, 0.25, [(58.75, 21.67), (61.35, 21.67)]),
    ("/ESP32-S3/TXD0", B, 0.25, [(60.75, 20.4), (60.75, 35.4), (60.15, 36.0), (55.6, 36.0), (55.0, 36.6), (55.0, 41.0)]),
    ("/ESP32-S3/RXD0", B, 0.25, [(61.35, 21.67), (61.35, 36.0), (60.75, 36.6), (58.2, 36.6), (57.54, 37.26),
                                 (57.54, 41.0)]),
    ("/ESP32-S3/BOOT", F, 0.25, [(34.8, 13.2), (33.6, 14.4), (33.15, 14.9)]),
    ("/ESP32-S3/BOOT", F, 0.25, [(26.85, 14.9), (33.15, 14.9)]),        # las dos patas "2" de SW2
    # ================= módulo -> MS51 (VSGDR): MS_TX/RX/RST bajan por vías y van en bus por la cara inferior
    ("MS_TX", F, 0.25, [(41.25, 28.02), (39.75, 28.02)]),
    ("MS_RX", F, 0.25, [(41.25, 29.29), (39.75, 29.29)]),
    ("MS_RST", F, 0.25, [(41.25, 30.56), (39.75, 30.56)]),
    ("MS_TX", B, 0.25, [(39.75, 28.02), (30.0, 28.02), (30.0, 41.4), (21.0, 41.4)]),
    ("MS_RX", B, 0.25, [(39.75, 29.29), (30.4, 29.29), (30.4, 42.0), (23.6, 42.0)]),
    ("MS_RST", B, 0.25, [(39.75, 30.56), (30.8, 30.56), (30.8, 42.75), (28.2, 42.75)]),
    ("MS_TX", F, 0.25, [(21.0, 41.4), (21.0, 40.82)]),
    ("MS_RX", F, 0.25, [(23.6, 42.0), (23.6, 40.82)]),
    ("MS_RST", F, 0.25, [(28.2, 42.75), (28.2, 40.82)]),
    # R8-R10 (1 kΩ) -> J4 (cara inferior) ; TP5/TP6 entre las resistencias
    ("/Conector VSGDR/VSG_S", F, 0.25, [(21.0, 39.18), (21.0, 36.0)]),
    ("/Conector VSGDR/VSG_S", F, 0.25, [(21.0, 39.18), (18.8, 39.5)]),
    ("/Conector VSGDR/VSG_D", F, 0.25, [(23.6, 39.18), (25.8, 39.8)]),
    ("/Conector VSGDR/VSG_D", F, 0.25, [(25.8, 39.8), (25.8, 37.4), (26.12, 37.08), (26.12, 36.0)]),
    ("/Conector VSGDR/VSG_R", F, 0.25, [(28.2, 39.18), (28.2, 37.4), (28.66, 36.94), (28.66, 36.0)]),
    # ================= LEDs
    ("/ESP32-S3/LED_EST", F, 0.25, [(53.18, 34.35), (53.18, 36.5), (53.68, 37.0), (54.68, 37.0)]),
    ("Net-(D6-A)", F, 0.25, [(56.32, 37.0), (57.81, 37.0)]),
    ("Net-(D5-A)", F, 0.25, [(32.32, 31.5), (32.32, 32.4), (35.79, 32.4), (35.79, 31.5)]),
] + [
    # ================= alimentación del driver de puerta (VDD_DRV = +12V por R26; C15, R13 y R16)
    ("/Corte/VDD_DRV", F, 0.4, [(19.72, 56.3), (19.42, 56.6), (19.42, 58.0)]),
    ("/Corte/VDD_DRV", F, 0.4, [(19.72, 56.3), (21.33, 55.0)]),
    ("/Corte/VDD_DRV", F, 0.4, [(21.33, 55.0), (22.45, 56.12), (22.45, 56.78)]),
    # DRV_IN: AND de diodo (R18 pad 2 + ánodo de D9) -> puerta de Q4 (pad 1, abajo a la dcha.)
    ("/Corte/DRV_IN", F, 0.25, [(26.025, 57.55), (26.025, 58.875), (26.6, 59.45), (27.8, 59.45)]),
    ("/Corte/DRV_IN", F, 0.25, [(26.6, 59.45), (26.4, 59.65), (26.4, 61.9), (24.94, 61.9)]),
    # DRV_N: drenador de Q4 -> R16 (pull-up) y puerta de Q5, por debajo de C15
    ("/Corte/DRV_N", F, 0.25, [(22.45, 58.43), (22.45, 60.95)]),
    ("/Corte/DRV_N", F, 0.25, [(16.44, 60.95), (23.06, 60.95)]),
    # ================= MÓDULO -> ZONA DE MEDIDA / DRIVER (bloque 11)
    # Pin izq. 5 (IO5 GATE_EN): vía junto al pad y carril en la cara inferior bajo el módulo (x 41,6).
    ("GATE_EN", F, 0.25, [(41.25, 21.67), (39.75, 21.67)]),
    # GATE_EN baja, gira al oeste y sube por vía al pasillo superior
    ("GATE_EN", B, 0.25, [(39.75, 21.67), (41.6, 21.67), (41.6, 38.2), (36.6, 38.2)]),
    # pasillo norte-sur (cara superior): GATE_EN en x 34,0 y gira al oeste en y 54,9 hasta R17/R18 (sin vías)
    ("GATE_EN", F, 0.25, [(36.6, 38.2), (34.0, 38.2), (34.0, 54.3), (33.4, 54.9), (24.0, 54.9), (23.35, 55.5),
                          (23.35, 57.55), (24.375, 57.55)]),
    ("GATE_EN", F, 0.25, [(23.35, 55.9), (24.47, 55.9)]),
    # I2C del INA226 (pines 20 SCL = IO12, 21 SDA = IO13) y ALERT (pin 22): horizontales a 1 mm y pasillo
    # vertical a 1,3 mm (x 35,0 / 36,3 / 37,6) hasta el abanico de U4 (pines 5, 4, 3)
    ("INA_SCL", F, 0.2, [(49.37, 34.35), (49.37, 40.6), (35.0, 40.6), (35.0, 54.0), (36.3, 55.3), (36.3, 57.05)]),
    ("INA_SDA", F, 0.2, [(50.63, 34.35), (50.63, 41.6), (36.3, 41.6), (36.3, 54.8), (36.8, 55.3), (36.8, 57.05)]),
    ("INA_ALERT", F, 0.2, [(51.91, 34.35), (51.91, 42.6), (37.6, 42.6), (37.6, 55.0), (37.3, 55.3), (37.3, 57.05)]),
    # pull-ups al este del pasillo: ALERT directo; SDA y SCL saltan por la cara inferior
    ("INA_ALERT", F, 0.25, [(39.68, 46.0), (37.6, 46.0)]),
    ("INA_SDA", F, 0.25, [(39.68, 47.6), (38.9, 47.6)]),
    ("INA_SDA", B, 0.25, [(38.9, 47.6), (36.3, 47.6)]),
    ("INA_SCL", F, 0.25, [(39.68, 49.2), (38.9, 49.2)]),
    ("INA_SCL", B, 0.25, [(38.9, 49.2), (35.0, 49.2)]),
    ("+3V3", F, 0.3, [(39.5, 43.6), (41.32, 45.42), (41.32, 49.2)]),
    # ALERT -> cátodo de D9 (disparo del corte): vía bajo el pasillo y por la cara inferior al oeste y al sur
    ("INA_ALERT", B, 0.25, [(37.6, 53.5), (30.4, 53.5), (30.4, 61.4), (29.4, 62.4)]),
    ("INA_ALERT", F, 0.25, [(29.4, 62.4), (29.05, 62.75), (27.8, 62.75)]),
    # U4: A1/A0 (pines 1-2) a GND por encima ; 3V3 por debajo del cuerpo a pin 6 y C14 ; GND (pin 7) a vía ;
    # VBUS (pin 8) -> R25 (10 Ω) -> VOUT (pad superior de J6)
    ("GND", F, 0.25, [(37.8, 57.05), (37.8, 56.3), (38.3, 56.3), (38.3, 57.05)]),
    ("GND", F, 0.25, [(38.3, 56.3), (39.2, 56.3)]),
    ("+3V3", F, 0.3, [(36.3, 59.43), (36.3, 61.35)]),
    ("+3V3", F, 0.3, [(36.3, 59.43), (34.4, 59.43)]),
    ("GND", F, 0.25, [(36.8, 61.35), (36.8, 62.5), (36.65, 62.75)]),
    ("GND", F, 0.3, [(34.4, 60.97), (34.4, 62.0), (35.2, 62.0), (35.95, 62.75), (36.65, 62.75)]),
    ("Net-(U4-Vbus)", F, 0.25, [(37.3, 61.35), (37.3, 63.2), (36.7, 63.8), (35.6, 63.8)]),
    ("VOUT", F, 0.3, [(35.6, 65.42), (33.6, 65.42)]),
    ("GND", F, 0.3, [(26.12, 55.9), (27.3, 55.9)]),                       # R17 (GND) a vía: el pad queda bajo GATE_EN
    # 3V3: desde la pista de TP3 por la cara inferior (x 15,5) -> rama norte (y 43,6) a los pull-ups y rama sur
    # (y 57,3) hasta una vía junto al driver -> C14 / U4 por la cara superior
    ("+3V3", B, 0.4, [(14.0, 33.0), (15.5, 34.5), (15.5, 57.3), (29.6, 57.3)]),
    ("+3V3", B, 0.4, [(15.5, 43.6), (39.5, 43.6)]),
    ("+3V3", F, 0.3, [(29.6, 57.3), (31.73, 59.43), (34.4, 59.43)]),
]
VIAS = [  # red, (x, y), diámetro, taladro
    # GND del buck al plano inferior (entrada, U1, salida)
    ("GND", (14.6, 23.8), 0.6, 0.3), ("GND", (16.2, 23.8), 0.6, 0.3),
    ("GND", (21.9, 28.4), 0.6, 0.3), ("GND", (21.4, 30.6), 0.6, 0.3),
    ("GND", (29.8, 24.3), 0.6, 0.3), ("GND", (31.2, 24.3), 0.6, 0.3),
    ("GND", (33.5, 24.3), 0.6, 0.3),
    ("/Corte/GATE", (2.4, 64.3), 0.6, 0.3),
    ("/Corte/GATE", (9.2, 64.3), 0.6, 0.3),
    ("INA_ALERT", (29.4, 62.4), 0.6, 0.3), ("INA_ALERT", (37.6, 53.5), 0.6, 0.3),
    # bloque 11 (zona de medida / driver)
    ("GATE_EN", (39.75, 21.67), 0.6, 0.3),             ("GATE_EN", (36.6, 38.2), 0.6, 0.3),
    ("INA_SDA", (38.9, 47.6), 0.6, 0.3), ("INA_SDA", (36.3, 47.6), 0.6, 0.3),
    ("INA_SCL", (38.9, 49.2), 0.6, 0.3), ("INA_SCL", (35.0, 49.2), 0.6, 0.3),
    ("+3V3", (39.5, 43.6), 0.6, 0.3), ("+3V3", (29.6, 57.3), 0.6, 0.3), ("+3V3", (14.0, 33.0), 0.6, 0.3),
    ("GND", (39.2, 56.3), 0.6, 0.3), ("GND", (36.65, 62.75), 0.6, 0.3), ("GND", (27.3, 55.9), 0.6, 0.3),
    ("GND", (23.9, 58.9), 0.6, 0.3), ("GND", (18.0, 58.6), 0.6, 0.3),     # islas GND del driver discreto (Q4, Q5/C15)
    ("/ESP32-S3/BOOT", (40.6, 11.7), 0.6, 0.3), ("GND", (37.5, 26.95), 0.6, 0.3),
    # islas de GND superior: NT1 (unión PGND-GND), C10, lado derecho del módulo (J3, D6)
    ("GND", (14.65, 46.0), 0.6, 0.3), ("GND", (14.65, 48.6), 0.6, 0.3), ("GND", (14.6, 53.6), 0.6, 0.3),
    ("GND", (37.5, 19.75), 0.6, 0.3), ("GND", (54.2, 35.85), 0.6, 0.3),
    # USB
    ("/ESP32-S3/USB_DP", (49.05, 14.95), 0.6, 0.3), ("/ESP32-S3/USB_DN", (50.95, 14.95), 0.6, 0.3),
    ("/ESP32-S3/USB_DP", (43.5, 33.1), 0.6, 0.3), ("/ESP32-S3/USB_DN", (44.1, 31.2), 0.6, 0.3),
    ("VBUS", (47.55, 9.4), 0.8, 0.4), ("VBUS", (52.45, 9.4), 0.8, 0.4), ("VBUS", (50.0, 10.0), 0.8, 0.4),
    ("VBUS", (57.22, 11.4), 0.8, 0.4), ("VBUS", (22.3, 20.0), 0.8, 0.4),
    ("GND", (50.0, 14.95), 0.6, 0.3), ("GND", (45.9, 9.3), 0.6, 0.3), ("GND", (54.1, 9.2), 0.6, 0.3),
    ("GND", (44.68, 13.8), 0.6, 0.3), ("GND", (55.32, 13.8), 0.6, 0.3), ("GND", (58.78, 13.8), 0.6, 0.3),
    ("GND", (60.6, 2.67), 0.6, 0.3), ("GND", (60.6, 6.72), 0.6, 0.3),
    # módulo, lado izquierdo
    ("/ESP32-S3/EN", (38.32, 21.95), 0.6, 0.3), ("/ESP32-S3/EN", (38.32, 13.6), 0.6, 0.3),
    ("/ESP32-S3/BOOT", (60.0, 28.2), 0.6, 0.3),
    ("/ESP32-S3/TXD0", (60.75, 20.4), 0.6, 0.3), ("/ESP32-S3/RXD0", (61.35, 21.67), 0.6, 0.3), ("/ESP32-S3/BOOT", (34.8, 13.2), 0.6, 0.3),
    ("MS_TX", (39.75, 28.02), 0.6, 0.3), ("MS_RX", (39.75, 29.29), 0.6, 0.3), ("MS_RST", (39.75, 30.56), 0.6, 0.3),
    ("MS_TX", (21.0, 41.4), 0.6, 0.3), ("MS_RX", (23.6, 42.0), 0.6, 0.3), ("MS_RST", (28.2, 42.75), 0.6, 0.3),
]


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def net(board, name):
    ni = board.FindNet(name)
    if ni is None:
        raise RuntimeError("no existe la red " + name)
    return ni


def add_track(board, n, layer, w, a, b):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(pt(*a))
    t.SetEnd(pt(*b))
    t.SetWidth(mm(w))
    t.SetLayer(layer)
    t.SetNet(n)
    t.SetLocked(True)
    board.Add(t)


def add_via(board, n, xy, d, drill):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pt(*xy))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(F, B)
    v.SetWidth(mm(d))
    v.SetDrill(mm(drill))
    v.SetNet(n)
    v.SetLocked(True)
    board.Add(v)


def add_zone(board, name, n, layer, poly, prio, clearance, connection, min_w=0.25):
    z = pcbnew.ZONE(board)
    z.SetZoneName("auto:" + name)
    z.SetLayer(layer)
    z.SetNet(n)
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(mm(clearance))
    z.SetMinThickness(mm(min_w))
    z.SetPadConnection(connection)
    z.SetThermalReliefGap(mm(0.4))
    z.SetThermalReliefSpokeWidth(mm(1.0))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in poly:
        ol.Append(mm(OX + x), mm(OY + y))
    board.Add(z)
    return z


def main():
    board = pcbnew.LoadBoard(PCB)
    # limpiar lo generado antes por este script
    # (recoger todo ANTES de borrar: borrar mientras se recorre rompe los tipos de SWIG)
    tracks = [t for t in board.GetTracks() if t.IsLocked()]
    zones = [z for z in board.Zones() if z.GetZoneName().startswith("auto:")]
    for it in tracks + zones:
        board.Remove(it)

    for name, netname, layers, poly in POWER_ZONES:
        for ly in layers:
            suf = "" if len(layers) == 1 else ("_F" if ly == F else "_B")
            # SMD de potencia con conexión completa; THT (Faston, relé) con radios térmicos de 1 mm
            add_zone(board, name + suf, net(board, netname), ly, poly, 10, 0.5, pcbnew.ZONE_CONNECTION_THT_THERMAL)
    # plano de GND (señal) en ambas caras; prioridad baja: se aparta de las zonas de potencia
    for ly, poly in ((B, GND_POLY_B), (F, GND_POLY_F)):
        add_zone(board, "GND" + ("_B" if ly == B else "_F"), net(board, "GND"), ly, poly, 0, 0.3,
                 pcbnew.ZONE_CONNECTION_THERMAL, min_w=0.2)

    for netname, pts in STITCH.items():
        for xy in pts:
            add_via(board, net(board, netname), xy, 0.8, 0.4)
    for netname, xy, d, drill in VIAS:
        add_via(board, net(board, netname), xy, d, drill)
    for netname, layer, w, a, b in chamfer(board, TRACKS):
        add_track(board, net(board, netname), layer, w, a, b)

    # C11 (GND) va por pista a C8: conexión sólida al plano (con radios térmicos solo cabría uno)
    for pd in board.FindFootprintByReference("C11").Pads():
        if pd.GetNetname() == "GND":
            pd.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    # U4 pin 7 (GND) va por pista a su vía; con radios térmicos solo cabría uno junto al borde del plano
    for pd in board.FindFootprintByReference("U4").Pads():
        if pd.GetNumber() == "7":
            pd.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    n = stitch_gnd(board)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(PCB)
    print("rutado guardado:", PCB, "-", n, "vías de cosido GND")


def chamfer(board, tracks):
    """Sin esquinas de 90° (ni agudas): en cada vértice donde se unen exactamente dos tramos de la misma red y capa
    con un ángulo <= 134°, se sustituye la esquina por un chaflán a 45° (retranqueo s = 0,5 + ancho, sin pasar del
    45 % de cada tramo). Las esquinas que caen dentro de un pad o de una vía se dejan (quedan ocultas por el cobre).
    Las uniones en T no se tocan. Devuelve una lista de segmentos (red, capa, ancho, a, b)."""
    import math
    from collections import defaultdict
    segs = []
    for netname, layer, w, pts in tracks:
        for a, b in zip(pts, pts[1:]):
            if a != b:
                segs.append([netname, layer, w, list(a), list(b)])
    key = lambda s, p: (s[0], s[1], round(p[0], 3), round(p[1], 3))
    vmap = defaultdict(list)
    for i, s in enumerate(segs):
        vmap[key(s, s[3])].append((i, 3))
        vmap[key(s, s[4])].append((i, 4))
    via_pts = {(n, round(x, 3), round(y, 3)) for n, (x, y), _, _ in VIAS}
    pads = [pd for fp in board.GetFootprints() for pd in fp.Pads()]

    def on_copper(netname, layer, x, y):
        if (netname, round(x, 3), round(y, 3)) in via_pts:
            return True
        p = pt(x, y)
        return any(pd.GetNetname() == netname and pd.IsOnLayer(layer) and pd.HitTest(p) for pd in pads)

    for (netname, layer, x, y), ends in vmap.items():
        if len(ends) != 2 or on_copper(netname, layer, x, y):
            continue
        dirs, lens = [], []
        for i, e in ends:
            o = segs[i][4] if e == 3 else segs[i][3]          # el otro extremo del tramo
            dx, dy = o[0] - x, o[1] - y
            ln = math.hypot(dx, dy)
            dirs.append((dx / ln, dy / ln))
            lens.append(ln)
        cosang = dirs[0][0] * dirs[1][0] + dirs[0][1] * dirs[1][1]
        if cosang < math.cos(math.radians(134)):            # recta o curva a 45°: se deja
            continue
        w = min(segs[i][2] for i, _ in ends)
        s = min(0.5 + w, 0.45 * lens[0], 0.45 * lens[1])
        new = []
        for (i, e), d in zip(ends, dirs):
            q = [x + d[0] * s, y + d[1] * s]
            segs[i][e] = q                                    # acorta el tramo hasta el inicio del chaflán
            new.append(q)
        segs.append([netname, layer, w, new[0], new[1]])
    return [(s[0], s[1], s[2], tuple(s[3]), tuple(s[4])) for s in segs]


def stitch_gnd(board, pitch=4.0, d=0.6, drill=0.3):
    """Vías de cosido GND en rejilla: solo donde la vía cabe entera (con 0,15 mm de margen) dentro del relleno
    GND de las DOS caras, así queda a >= 0,45 mm del cobre de otras redes. Respeta 0,25 mm entre taladros y no
    pone vías bajo el módulo ESP32."""
    import math
    zf = [z for z in board.Zones() if z.GetZoneName() == "auto:GND_F"][0]
    zb = [z for z in board.Zones() if z.GetZoneName() == "auto:GND_B"][0]
    holes = []
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            holes.append((t.GetPosition(), t.GetDrillValue() / 2))
    for fp in board.GetFootprints():
        for pd in fp.Pads():
            if pd.HasHole():
                holes.append((pd.GetPosition(), max(pd.GetDrillSize().x, pd.GetDrillSize().y) / 2))
    u2 = board.FindFootprintByReference("U2").GetCourtyard(F).BBox()
    u2.Inflate(mm(0.5))
    r_chk = mm(d / 2 + 0.15)
    gnd = net(board, "GND")
    count = 0
    y = 1.5
    while y < H - 1.0:
        x = 1.5
        while x < W - 1.0:
            c = pt(x, y)
            ok = not u2.Contains(c)
            pts = [c] + [pcbnew.VECTOR2I(c.x + int(r_chk * math.cos(a * math.pi / 4)),
                                         c.y + int(r_chk * math.sin(a * math.pi / 4))) for a in range(8)]
            ok = ok and all(zf.HitTestFilledArea(F, p) and zb.HitTestFilledArea(B, p) for p in pts)
            if ok:
                for hp, hr in holes:
                    if math.hypot(hp.x - c.x, hp.y - c.y) - hr - mm(drill / 2) < mm(0.35):
                        ok = False
                        break
            if ok:
                add_via(board, gnd, (x, y), d, drill)
                holes.append((c, mm(drill / 2)))
                count += 1
            x += pitch
        y += pitch
    return count


if __name__ == "__main__":
    main()
