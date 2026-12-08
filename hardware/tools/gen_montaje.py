"""Plan de montaje en HTML de la placa Wi-Fi (Python de KiCad).

Uso:  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" gen_montaje.py
Lee la placa (posiciones, pads y patio de cada huella) y el pedido de TME (BOM_TME_detalle.csv) y escribe
WanptekWifiBridge/montaje/plan-montaje.html: pasos de colocación sobre la pasta con un mapa de la placa por paso,
soldadura a mano, revisión sin tensión, primer arranque, pruebas en banco e instalación en la fuente.
El progreso (piezas colocadas y pruebas hechas) se guarda en el navegador (localStorage).
El iBOM (placa-wifi-ibom.html) se genera aparte con el plugin InteractiveHtmlBom.
"""
import csv
import json
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_pcb import PCB, PROJ  # noqa: E402

OUT_DIR = os.path.join(PROJ, "montaje")
OUT = os.path.join(OUT_DIR, "plan-montaje.html")
BOM_TME = os.path.join(PROJ, "fabricacion", "BOM_TME_detalle.csv")

KIND = {"R": "Resistencia", "C": "Condensador", "D": "Diodo", "L": "Bobina", "FB": "Ferrita", "F": "Fusible PTC",
        "Q": "Transistor", "U": "Integrado", "J": "Conector", "RS": "Shunt"}

PKG = {"R_0603_1608Metric": "0603", "C_0603_1608Metric": "0603", "C_0805_2012Metric": "0805",
       "L_0805_2012Metric": "0805", "C_1206_3216Metric": "1206", "LED_0603_1608Metric": "0603",
       "D_SOD-123": "SOD-123", "D_SMB": "SMB", "Fuse_1812_4532Metric": "1812", "CP_Elec_6.3x5.4": "6,3 × 5,4",
       "TSOT-23-6": "TSOT-23-6", "SOT-23": "SOT-23", "TSSOP-10_3x3mm_P0.5mm": "VSSOP-10",
       "Infineon_PG-TDSON-8_6.15x5.15mm": "PG-TDSON-8", "L_DDY_SFE4030A": "4 × 4",
       "R_Shunt_2512_Kelvin_Bourns_CRE2512": "2512", "ESP32-S3-WROOM-1U": "módulo",
       "USB_C_Receptacle_HRO_TYPE-C-31-M-12_GCT_USB4105": "USB-C", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical": "JST XH",
       "Faston_6.3mm_Xucheng_EST026": "Faston 6,3", "PinSocket_1x05_P2.54mm_Vertical": "hembra 1×5"}

LABEL = {"U1": "AP63200", "Q1": "BSC028N06NS", "U2": "ESP32-S3-WROOM-1U", "U4": "INA226", "J1": "JST XH 2 p", "J2": "USB-C",
         "J4": "Zócalo VSGDR", "J5": "Faston", "FB1": "Ferrita 600 Ω", "F1": "PTC 0,75 A", "D5": "LED rojo",
         "RS1": "2 mΩ"}

# Pasos de colocación. Cada línea: (referencias, nota). Las líneas con el mismo valor y huella van juntas.
STAGES = [
    dict(id="fino", title="Lo fino, con la pasta recién puesta", where="Toda la placa", kind="cama",
         tip="Empieza por U4: es la única pieza de paso 0,5 mm y la que más precisión pide. "
             "Todos los integrados llevan el pin 1 marcado en la serigrafía.",
         lines=[
             (["U4"], "Pin 1 (punto) arriba a la derecha: las patas 1-5 miran hacia el módulo. Paso de 0,5 mm: "
                      "céntrala con el microscopio antes de soltarla."),
             (["U1"], "Pin 1 (FB) arriba a la izquierda. Girado 180° también encaja en los pads y se rompe al alimentarlo: "
                      "busca el punto o el bisel con lupa."),
             (["Q1", "Q2"], "Q1: las cuatro patas (1-3 fuente, 4 puerta) hacia abajo y la lengüeta de drenador hacia "
                            "arriba. Q2 al revés: patas hacia arriba. Las fuentes de los dos quedan enfrentadas. "
                            "No añadas pasta al pad grande: el MOSFET flotaría y se saldría de las patas."),
             (["Q4", "Q5"], "SOT-23: la pata sola (drenador) a la izquierda."),
         ]),
    dict(id="modulo", title="Módulo ESP32-S3 y USB-C", where="Arriba a la derecha", kind="cama",
         tip="El módulo es MSL 3: si la bolsa lleva días abierta, hornéalo antes (según la etiqueta de la bolsa).",
         lines=[
             (["U2"], "Conector u.FL hacia arriba (hacia el USB-C) y pin 1 arriba a la izquierda. Alinea las almenas "
                      "mirando dos esquinas opuestas al microscopio. El pad de masa central ya lleva la pasta en "
                      "cuadrícula de la plantilla."),
             (["J2"], "Las espigas de plástico entran en sus agujeros y centran el conector; la boca queda enrasada "
                      "con el borde. Las cuatro patas de la carcasa se sueldan a mano en el paso 7."),
         ]),
    dict(id="alim", title="Alimentación", where="Arriba a la izquierda", kind="cama",
         tip="Cadena de 12 V (F1 → FB1 → D3) y buck. Coloca primero el divisor de FB, que es el que fija los 3,3 V.",
         lines=[
             (["R28"], "Divisor de FB: R28 (30k1) es la de arriba. Cambiada con R27 la salida se queda en ~1 V y el "
                       "módulo no arranca. Las 0603 casi no llevan marca: no mezcles las tiras."),
             (["R27"], "Divisor de FB: R27 (93k1) es la de abajo, pegada al pin FB."),
             (["C17"], "Condensador C0G de 56 pF en paralelo con R27."),
             (["D3", "D4"], "Banda del cátodo a la izquierda (hacia VIN_BUCK, el nodo común del OR)."),
             (["F1"], "Sin polaridad."),
             (["FB1"], "Sin polaridad."),
             (["C4", "C5"], ""),
             (["C2", "C3"], ""),
             (["C6", "C7", "C8"], "Salida del buck, junto al módulo."),
         ]),
    dict(id="modpas", title="Alrededor del módulo", where="Centro y derecha", kind="cama",
         tip="Desacoplo y arranque del ESP32, USB, los dos LED y las resistencias serie hacia el conector VSGDR.",
         lines=[
             (["C9"], ""),
             (["C10"], ""),
             (["C11", "C13"], ""),
             (["R2", "R3"], "R2: pull-up de EN. R3: pull-up de BOOT."),
             (["R5", "R6"], "CC1 y CC2 del USB-C (5k1 a masa)."),
             (["R7"], "Carcasa del USB a masa, en paralelo con C12."),
             (["C12"], ""),
             (["R1", "R4"], "Resistencias de los LED."),
             (["D5", "D6"], "Cátodo a masa: D5 con el cátodo a la izquierda, D6 a la derecha. Comprueba la polaridad "
                            "de la tira con el polímetro en modo diodo (se enciende flojo) antes de colocar."),
             (["R8", "R9", "R10"], "1 kΩ en serie hacia S, D y R del conector VSGDR."),
         ]),
    dict(id="medida", title="Medida y corte", where="Mitad de abajo", kind="cama",
         tip="INA226 y su red, el driver discreto de puerta y el diodo del disparo por ALERT.",
         lines=[
             (["C14"], "Desacoplo del INA226, pegado a su pin 6."),
             (["C15"], "Alimentación del driver (VDD_DRV)."),
             (["R25", "R26"], ""),
             (["R12", "R19", "R13"], "R12 y R19: pull-ups de SDA y SCL. R13: encendido suave de la puerta."),
             (["R11", "R16", "R18"], ""),
             (["R15", "R17"], ""),
             (["R14"], ""),
             (["D9"], "Banda del cátodo hacia abajo (hacia INA_ALERT). Al revés, el disparo por ALERT no abre el corte."),
         ]),
    dict(id="grande", title="Lo grande, y a la placa caliente", where="Toda la placa", kind="cama",
         tip="Lo último antes de calentar, para que no estorbe al colocar lo pequeño. Después: placa caliente.",
         lines=[
             (["L1"], "Sin polaridad."),
             (["C1"], "Electrolítico: el positivo a la izquierda, así que la marca negra del lado negativo queda a la "
                      "derecha."),
             (["RS1"], "Sin polaridad. Las dos tomas Kelvin pequeñas (arriba) solo llevan pasta, no componente."),
             (["D7", "D8"], "Banda del cátodo hacia abajo, hacia el borde de la placa, en los dos."),
         ]),
    dict(id="mano", title="A mano, con la placa ya fría", where="Conectores pasantes", kind="mano",
         tip="Antes de nada, suelda las cuatro patas de la carcasa de J2 (USB-C). Los Faston van a planos de 2 oz por "
             "las dos caras: precalienta la placa a ~130 °C en la placa caliente y usa una punta gorda a 380-400 °C. "
             "Si el estaño no moja el agujero en 3-4 s, sube el precalentamiento, no la punta.",
         lines=[
             (["J1"], "La pestaña de la carcasa hacia fuera de la placa, como en la serigrafía. Pin 1 = +12 V."),
             (["J5", "J6", "J7", "J8"], "Perpendiculares a la placa y apoyados del todo: suelda una pata, endereza "
                                        "y suelda la otra. Llenado completo del agujero (lleva 10 A)."),
             (["J4"], "¡En la CARA DE ABAJO! Se mete por abajo y se suelda por arriba. Para que quede recta, enchufa "
                      "una tira macho de 5 en el zócalo mientras sueldas. Comprueba que la serigrafía V S G D R de la "
                      "cara de abajo coincide con el conector del display."),
         ]),
]

SKIP_NOTE = {"D1": "hueco por si hiciera falta", "SW1": "el USB nativo reinicia solo",
             "SW2": "puentea los pads con unas pinzas si el firmware deja de arrancar",
             "U3": "USB solo de desarrollo, las pistas pasan por sus pads",
             "J3": "opcional, tira macho de 3"}

CHECKS = [
    dict(id="rev", title="Revisión sin tensión", tag="Polímetro",
         tip="Con la placa fría y sin nada conectado. Si algo falla aquí, no la alimentes.",
         items=[
             ("Microscopio: puentes de estaño en U4 (0,5 mm), U1, Q4/Q5 y las almenas del módulo; fuera con flux y malla.", ""),
             ("Microscopio: bolas de estaño sueltas bajo el módulo o junto al USB-C.", ""),
             ("TP1 (+12V) a TP4 (GND): sin cortocircuito.", "sube hacia kΩ mientras cargan los condensadores"),
             ("TP3 (3V3) a TP4 (GND): sin cortocircuito.", "algunos kΩ o más"),
             ("J7 (−IN) a TP4 (GND): unidos por NT1.", "≈ 0 Ω"),
             ("J5 (+IN) a J6 (+OUT): continuidad por el shunt.", "≈ 0 Ω (lo que midan las puntas)"),
             ("Modo diodo, roja en J7 y negra en J6: D7 en directa.", "≈ 0,6-0,7 V; al revés, OL"),
             ("Modo diodo, roja en J7 y negra en J8: D8 en directa.", "≈ 0,6-0,7 V"),
             ("Modo diodo, roja en J8 y negra en J7: D8 en inversa y los MOSFET apagados (puertas a 0 por R15).", "OL"),
         ]),
    dict(id="arr", title="Primer arranque", tag="Fuente limitada",
         tip="Alimenta J1 con 12 V desde una fuente de banco limitada a 150 mA (vale la propia APS3010, que es "
             "flotante). Sin USB, sin Faston conectados.",
         items=[
             ("Consumo en reposo, sin firmware en el módulo.", "unas decenas de mA; si toca el límite, corta y busca el corto"),
             ("TP2 (VIN_BUCK) a TP4.", "≈ 11,7 V (12 V menos D3)"),
             ("TP3 (3V3) a TP4. LED D5 encendido.", "3,27 V (± 2 %)"),
             ("Temperatura de U1 y L1 al dedo tras un minuto: templadas como mucho.", ""),
             ("Quita los 12 V y conecta el USB-C al PC: el PC ve el ESP32-S3 (USB JTAG/serial, VID 303A).", ""),
             ("esptool --chip esp32s3 flash_id", "flash de 8 MB"),
             ("Con USB y 12 V a la vez no pasa nada (OR de D3 y D4).", "3V3 sigue en 3,27 V"),
         ]),
    dict(id="banco", title="Pruebas en banco", tag="Firmware de prueba",
         tip="Firmware de firmware/esp32-bringup grabado. Además del USB, 12 V en J1: el driver de los MOSFET se "
             "alimenta de +12V y sin ellos el corte no cierra nunca. Ojo: con el USB al PC, GND queda a tierra a través del PC.",
         items=[
             ("Escaneo I²C: INA226 en 0x40.", "Manufacturer ID 0x5449, Die ID 0x2260"),
             ("Camino de potencia: 5 V / 1 A de otra fuente en J5 (+) y J7 (−), resistencia de carga entre J6 y J8.", ""),
             ("GATE_EN = 0: sin tensión en la carga.", "≈ 0 V"),
             ("GATE_EN = 1: la carga ve los 5 V; el INA226 lee bus y corriente.", "coinciden con el polímetro"),
             ("Disparo: límite de corriente del INA226 por debajo de la de carga → el corte se abre solo, sin firmware.", "re-arme leyendo Mask/Enable"),
             ("Calentamiento: APS3010 en CC a 10 A sobre J5/J7, con J6 y J8 unidos por un cable grueso, 5 minutos.", "Q1/Q2 y RS1 tibios (< 60 °C)"),
             ("Caída añadida a 10 A entre la entrada y la salida (J5→J6 más J7→J8).", "≈ 0,1 V"),
         ]),
    dict(id="inst", title="Instalación en la fuente", tag="Sin red",
         tip="Fuente desenchufada y condensadores descargados (mídelos). Haz fotos del cableado antes de tocarlo.",
         items=[
             ("Pendiente del diseño: medir el raíl de 12 V del USB con la salida ON, con carga y con un móvil cargando.", "anótalo; el buck funciona desde ~4 V"),
             ("Cable de J1 (JST XH 2 p) al raíl + + / − − del IP6525S: + a +12V, − a GND.", "polaridad antes de enchufar"),
             ("Rojo: placa de potencia → J5 (+IN); J6 (+OUT) → borne rojo.", "Faston hembra aislado, ≥ 1,5 mm²"),
             ("Negro: placa de potencia → J7 (−IN); J8 (−OUT) → borne negro.", "tirón firme a cada crimpado"),
             ("Antena: u.FL al módulo ANTES de fijar la placa; antena FPC en una zona de plástico, lejos de los cables de potencia.", ""),
             ("J4 enchufado en los pines VSGDR del display, con G en el centro y V en su sitio.", ""),
             ("Soportes de nylon en H1, H2 y H3; nada metálico del chasis cerca de los Faston.", ""),
         ]),
    dict(id="final", title="Prueba final", tag="Con red",
         tip="Primero sin carga y con la salida apagada.",
         items=[
             ("Al enchufar: el display del MS51 arranca normal y D5 se enciende.", ""),
             ("Lectura Modbus del MS51 desde el ESP32.", "V e I de consigna iguales al display"),
             ("5 V sin carga, corte cerrado: los bornes dan 5 V.", ""),
             ("Carga de 1 A, 5 A y 10 A: el INA226 frente al display de la fuente.", "anota la caída para compensarla"),
             ("Disparo por sobrecorriente con carga real.", ""),
             ("Caja cerrada: alcance del Wi-Fi.", ""),
         ]),
]

PREP = [
    ("Pasta", "Placa fijada con otras dos de tope, plantilla alineada a contraluz y fijada por un borde. Una sola pasada "
              "de rasqueta. Mira U4 y el módulo al microscopio: ni puentes de pasta ni pads vacíos."),
    ("Bolsas por referencia", "Cada línea lleva el símbolo de TME, el mismo de la etiqueta de la bolsa, y dice "
                              "si esa bolsa vuelve en un paso posterior o si ya puedes guardarla."),
    ("Dónde va cada una", "El mapa de cada paso marca las piezas; pasa el ratón por una referencia para verla. Para "
                          "la posición exacta y la polaridad, abre el iBOM: placa-wifi-ibom.html."),
    ("Placa caliente", "Precalienta a ~150 °C, sube hasta fundir la pasta (Sn63: 183 °C; SAC305: 217 °C) y deja "
                       "20-40 s por encima. El módulo es lo último en fundir: espera a que brillen sus almenas."),
]

MATERIAL = [
    "Antena FPC de 2,4 GHz con pigtail u.FL (IPEX MHF I), o pigtail u.FL → SMA de panel.",
    "4 Faston hembra aislados de 6,3 mm para 1,5 mm² (más si cortas los cables en medio) y crimpadora.",
    "Cable rojo y negro de 1,5 mm² (16 AWG o más grueso) para alargar los tramos que falten.",
    "Carcasa JST XHP-2, dos contactos SXH-001T-P0.6 y cable de 0,3 mm² para J1.",
    "Tres soportes de nylon (adhesivos o de pinza) para H1-H3.",
    "Tira macho de 5 pines (solo como guía para soldar J4 recto).",
    "Pasta de soldar, flux, malla y alcohol isopropílico.",
]


def mm(v):
    return round(pcbnew.ToMM(v), 2)


def bom_tme_rows():
    with open(BOM_TME, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def bom_dk():
    """Referencia -> símbolo de TME (el nombre se conserva de cuando el pedido era de DigiKey)."""
    return {r: row["TME symbol"] for row in bom_tme_rows() for r in row["Designator"].split(",")}


def board_data(board):
    bb = board.GetBoardEdgesBoundingBox()
    ox, oy = bb.GetX(), bb.GetY()
    parts = []
    for f in board.GetFootprints():
        ref = f.GetReference()
        if ref.startswith(("H", "NT")):
            continue
        bot = f.IsFlipped()
        pads = []
        for p in f.Pads():
            q, s = p.GetPosition(), p.GetSize()
            if s.x <= 0 or s.y <= 0:
                continue
            round_ = p.GetShape() in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL)
            pads.append([mm(q.x - ox), mm(q.y - oy), mm(s.x), mm(s.y), round(p.GetOrientationDegrees(), 1),
                         1 if round_ else 0, 1 if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else 0])
        try:
            cy = f.GetCourtyard(pcbnew.B_CrtYd if bot else pcbnew.F_CrtYd).BBox()
            box = [mm(cy.GetX() - ox), mm(cy.GetY() - oy), mm(cy.GetWidth()), mm(cy.GetHeight())]
        except Exception:
            box = None
        if not box or box[2] <= 0:
            xs = [p[0] for p in pads] or [mm(f.GetPosition().x - ox)]
            ys = [p[1] for p in pads] or [mm(f.GetPosition().y - oy)]
            box = [min(xs) - 1, min(ys) - 1, max(xs) - min(xs) + 2, max(ys) - min(ys) + 2]
        pos = f.GetPosition()
        parts.append(dict(r=ref, b=bot, x=mm(pos.x - ox), y=mm(pos.y - oy), box=box, pads=pads))
    return dict(w=mm(bb.GetWidth()), h=mm(bb.GetHeight()), parts=parts)


def main():
    board = pcbnew.LoadBoard(PCB)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    mpn = bom_dk()

    # en qué pasos aparece cada código (para "vuelve en el paso X")
    used = {}
    for i, st in enumerate(STAGES):
        for refs, _ in st["lines"]:
            for r in refs:
                used.setdefault(mpn.get(r, r), set()).add(i)

    stages, placed = [], set()
    for i, st in enumerate(STAGES):
        lines = []
        for refs, note in st["lines"]:
            f = fps[refs[0]]
            fpn = str(f.GetFPID().GetLibItemName())
            prefix = "".join(c for c in refs[0] if c.isalpha())
            code = mpn.get(refs[0], "")
            vals = {fps[r].GetValue() for r in refs}
            for r in refs:
                if r in placed:
                    raise SystemExit(f"{r} aparece dos veces")
                if mpn.get(r, "") != code:
                    raise SystemExit(f"{refs}: símbolos de TME distintos en la misma línea")
                placed.add(r)
            later = sorted(j + 1 for j in used.get(code, ()) if j > i)
            lines.append(dict(label=LABEL.get(refs[0], " / ".join(sorted(vals))), kind=KIND.get(prefix, prefix),
                              pkg=PKG.get(fpn, fpn), mpn=code, refs=refs, note=note, later=later))
        stages.append(dict(id=st["id"], title=st["title"], where=st["where"], tip=st["tip"], kind=st["kind"],
                           lines=lines))

    skip, missing = [], []
    for ref, f in sorted(fps.items()):
        if ref.startswith(("H", "NT", "TP")) or ref in placed:
            continue
        if ref in SKIP_NOTE:
            skip.append(dict(ref=ref, val=f.GetValue(), why=SKIP_NOTE[ref]))
        else:
            missing.append(ref)
    if missing:
        raise SystemExit(f"Sin paso ni 'no montar': {missing}")
    not_in_dk = sorted(r for r in placed if r not in mpn)
    if not_in_dk:
        raise SystemExit(f"Sin símbolo de TME: {not_in_dk}")
    extra_dk = sorted(r for r in mpn if r not in placed)
    if extra_dk:
        raise SystemExit(f"En el pedido de TME pero sin paso: {extra_dk}")

    data = dict(stages=stages, skip=skip, total=len(placed), board=board_data(board),
                checks=[dict(id=c["id"], title=c["title"], tag=c["tag"], tip=c["tip"],
                             items=[dict(t=t, e=e) for t, e in c["items"]]) for c in CHECKS],
                prep=[dict(t=t, d=d) for t, d in PREP], material=MATERIAL)
    os.makedirs(OUT_DIR, exist_ok=True)
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    html = html.replace("__W__", str(data["board"]["w"])).replace("__H__", str(data["board"]["h"]))
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(f"{OUT}: {len(placed)} piezas en {len(stages)} pasos, {len(skip)} sin montar, "
          f"{sum(len(c['items']) for c in CHECKS)} comprobaciones")


TEMPLATE = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Montaje · placa Wi-Fi APS3010</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap">
<style>
/* Una columna de pasos numerados; cada paso empareja el mapa de la placa (dónde) con su lista (qué). */
:root {
  --bg: #f4f6f2; --surface: #ffffff; --fg: #1b231e; --muted: #5a685f; --line: #d6ddd6;
  --accent: #9a4f12; --accent-soft: #f6e6d6; --mask: #1f3f6b; --mask-edge: #142c4d; --pad: #c8cfd8;
  --done: #23794a; --done-soft: #dcefe3; --warn: #8a5a00; --warn-soft: #fbefd2;
  --display: "IBM Plex Sans Condensed", "Arial Narrow", system-ui, sans-serif;
  --body: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #111613; --surface: #192019; --fg: #e4eae5; --muted: #98a79d; --line: #2b352f;
    --accent: #e39a58; --accent-soft: #3a2a1b; --mask: #18304f; --mask-edge: #2a4c78; --pad: #56606c;
    --done: #5cc58a; --done-soft: #1c3427; --warn: #e5b44f; --warn-soft: #362b13; color-scheme: dark;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font-family: var(--body); font-size: 15px; line-height: 1.5;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.wrap { max-width: 1100px; margin: 0 auto; padding-block: 28px 64px; display: grid; gap: 28px; }
h1, h2, h3 { font-family: var(--display); text-wrap: balance; margin: 0; line-height: 1.15; }
h1 { font-size: 2.1rem; font-weight: 700; }
h2 { font-size: 1.45rem; font-weight: 600; }
.eyebrow { font-family: var(--mono); font-size: 0.78rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
.lede { color: var(--muted); max-width: 70ch; margin: 6px 0 0; }
header.top { display: grid; gap: 6px; }
.mono { font-family: var(--mono); }
a { color: var(--accent); }

.bar { position: sticky; top: 0; z-index: 5; background: var(--bg); display: flex; flex-wrap: wrap; align-items: center;
  gap: 10px 16px; padding-block: 10px; border-bottom: 1px solid var(--line); }
.bar .count { font-family: var(--mono); font-variant-numeric: tabular-nums; font-weight: 600; }
.meter { flex: 1 1 160px; height: 8px; background: var(--line); border-radius: 4px; overflow: hidden; min-width: 100px; }
.meter > i { display: block; height: 100%; width: 0; background: var(--done); transition: width .25s; }
.nav { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 0.85rem; }
.btn { font: 500 0.85rem var(--body); color: var(--fg); background: var(--surface); border: 1px solid var(--line);
  border-radius: 6px; padding: 6px 12px; cursor: pointer; }
.btn:hover { border-color: var(--muted); }
.btn.danger { color: var(--warn); border-color: var(--warn); background: var(--warn-soft); }
.btn:focus-visible, .chip:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; }
.cards div { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 12px 14px; }
.cards b { display: block; font-family: var(--display); font-size: 1.02rem; margin-bottom: 2px; }
.cards p { margin: 0; color: var(--muted); font-size: 0.9rem; }

.part-title { display: flex; align-items: baseline; gap: 12px; padding-top: 10px; }
.part-title h2 { font-size: 1.7rem; }
.stage { display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 24px; padding-top: 22px; border-top: 1px solid var(--line); }
.stage-side { display: grid; gap: 10px; align-content: start; position: sticky; top: 60px; }
.stage-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 12px; }
.step { font-family: var(--mono); font-weight: 600; color: var(--accent); font-size: 1.05rem; }
.where { color: var(--muted); }
.stage-count { font-family: var(--mono); font-size: 0.85rem; color: var(--muted); font-variant-numeric: tabular-nums; margin-left: auto; }
.stage.complete .stage-count, .chk.complete .stage-count { color: var(--done); font-weight: 600; }
.tag { font: 600 0.72rem var(--mono); letter-spacing: 0.06em; text-transform: uppercase; padding: 2px 7px; border-radius: 4px;
  background: var(--accent-soft); color: var(--accent); }
.tag.hand { background: var(--warn-soft); color: var(--warn); }
.tip { margin: 8px 0 0; color: var(--muted); font-size: 0.92rem; max-width: 72ch; }

svg.map { width: 100%; height: auto; display: block; }
svg.map .outline { fill: var(--mask); stroke: var(--mask-edge); stroke-width: 0.4; }
svg.map .fp .box { fill: none; stroke: none; }
svg.map .pd { fill: var(--pad); opacity: .45; }
svg.map .fp.bottom .pd { fill: none; stroke: var(--pad); stroke-width: .3; opacity: .7; }
svg.map .fp.on .box { fill: var(--accent); fill-opacity: .22; stroke: var(--accent); stroke-width: .35; }
svg.map .fp.on .pd { fill: var(--accent); opacity: 1; }
svg.map .fp.bottom.on .pd { fill: none; stroke: var(--accent); stroke-width: .5; }
svg.map .fp.ok .box { fill: var(--done); fill-opacity: .25; stroke: var(--done); }
svg.map .fp.ok .pd { fill: var(--done); opacity: 1; }
svg.map .fp.hot .box { fill-opacity: .55; stroke: #fff; stroke-width: .6; }
svg.map text { font: 600 1.7px var(--mono); fill: #fff; paint-order: stroke; stroke: var(--mask); stroke-width: .5; pointer-events: none; }
.legend { font-size: 0.78rem; color: var(--muted); display: flex; flex-wrap: wrap; gap: 4px 10px; }
.legend i { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 4px; vertical-align: -1px; }

.lines { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 8px; }
.ln { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 4px 12px; align-items: start;
  background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; }
.ln.done { background: var(--done-soft); border-color: transparent; }
.ln input { width: 20px; height: 20px; margin: 3px 0 0; accent-color: var(--done); cursor: pointer; }
.ln-main { display: grid; gap: 6px; min-width: 0; }
.ln-top { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
.val { font-family: var(--mono); font-weight: 600; font-size: 1.02rem; }
.ln.done .val { color: var(--done); }
.meta { font-size: 0.85rem; color: var(--muted); }
.meta .code { font-family: var(--mono); color: var(--fg); }
.qty { font-family: var(--mono); font-size: 0.85rem; color: var(--muted); margin-left: auto; font-variant-numeric: tabular-nums; }
.chips { display: flex; flex-wrap: wrap; gap: 5px; }
.chip { font: 500 0.82rem var(--mono); padding: 3px 8px; border-radius: 5px; border: 1px solid var(--line);
  background: var(--bg); color: var(--fg); cursor: pointer; font-variant-numeric: tabular-nums; }
.chip:hover { border-color: var(--accent); }
.chip.ok { background: var(--done); border-color: var(--done); color: var(--surface); }
.bag { font: 500 0.78rem var(--body); padding: 2px 8px; border-radius: 4px; background: var(--bg); color: var(--muted); border: 1px solid var(--line); }
.bag.last { background: var(--accent-soft); color: var(--accent); border-color: transparent; font-weight: 600; }
.note { font-size: 0.88rem; color: var(--fg); border-left: 2px solid var(--accent); padding-left: 8px; max-width: 72ch; }

.chk { display: grid; gap: 8px; padding-top: 22px; border-top: 1px solid var(--line); }
.chk ul { list-style: none; margin: 4px 0 0; padding: 0; display: grid; gap: 6px; }
.chk li label { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 4px 12px; align-items: start;
  background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 9px 12px; cursor: pointer; }
.chk li.done label { background: var(--done-soft); border-color: transparent; }
.chk li input { width: 20px; height: 20px; margin: 2px 0 0; accent-color: var(--done); cursor: pointer; }
.chk .exp { font-family: var(--mono); font-size: 0.82rem; color: var(--muted); text-align: right; max-width: 34ch; }
.chk li.done .exp { color: var(--done); }

.end { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }
.end section { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 14px 16px; }
.end h3 { font-size: 1.1rem; margin-bottom: 6px; }
.end ul { margin: 0; padding-left: 20px; display: grid; gap: 4px; }
.end li { font-size: 0.92rem; }

@media (max-width: 760px) {
  h1 { font-size: 1.7rem; }
  .stage { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .stage-side { position: static; max-width: 360px; }
  .chk li label { grid-template-columns: auto minmax(0, 1fr); }
  .chk .exp { grid-column: 2; text-align: left; }
}
@media (prefers-reduced-motion: reduce) { .meter > i { transition: none; } }
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <span class="eyebrow">APS3010 · placa Wi-Fi (ESP32-S3 + INA226) · __W__ × __H__ mm</span>
    <h1>Plan de montaje</h1>
    <p class="lede">Primero todas las piezas SMD sobre la pasta, por zonas: lo fino con la pasta recién puesta y lo grande al final. Después la placa caliente, los conectores pasantes a mano y las comprobaciones antes de meterla en la fuente. Pulsa cada referencia al colocarla y marca cada prueba al hacerla: el progreso se guarda en este navegador.</p>
  </header>

  <div class="bar" role="status">
    <span class="count" id="count"></span>
    <div class="meter" aria-hidden="true"><i id="meter"></i></div>
    <span class="count" id="count2"></span>
    <div class="meter" aria-hidden="true"><i id="meter2"></i></div>
    <button class="btn" id="reset" type="button">Empezar de cero</button>
  </div>

  <div class="cards" id="prep"></div>

  <div class="part-title"><span class="eyebrow">Parte 1</span><h2>Colocar y soldar</h2></div>
  <main id="stages" style="display:grid;gap:28px"></main>

  <div class="part-title"><span class="eyebrow">Parte 2</span><h2>Comprobar e instalar</h2></div>
  <div id="checks" style="display:grid;gap:28px"></div>

  <div class="end">
    <section>
      <h3>No se montan</h3>
      <ul id="skip"></ul>
      <p class="meta" style="margin:8px 0 0">TP1-TP6 son pads de prueba, no piezas.</p>
    </section>
    <section>
      <h3>Material fuera del pedido de TME</h3>
      <ul id="material"></ul>
    </section>
  </div>
</div>

<script>
const DATA = __DATA__;
const KEY = 'wanptek-wifi-montaje';
let done = new Set();
try { done = new Set(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...done])); } catch (e) {} };
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const B = DATA.board;
const nChecks = DATA.checks.reduce((a, c) => a + c.items.length, 0);

function map(stageRefs) {
  const on = new Set(stageRefs);
  const fps = B.parts.map(p => {
    const cls = 'fp' + (p.b ? ' bottom' : '') + (on.has(p.r) ? ' on' : '');
    const pads = p.pads.map(([x, y, w, h, a, rnd, th]) => {
      const r = rnd ? Math.min(w, h) / 2 : Math.min(w, h) * 0.15;
      return `<rect class="pd" x="${(x - w / 2).toFixed(2)}" y="${(y - h / 2).toFixed(2)}" width="${w}" height="${h}" rx="${r.toFixed(2)}"${a ? ` transform="rotate(${-a} ${x} ${y})"` : ''}/>`;
    }).join('');
    const [bx, by, bw, bh] = p.box;
    const label = on.has(p.r) ? `<text x="${p.x}" y="${(p.y + 0.6).toFixed(2)}" text-anchor="middle">${p.r}</text>` : '';
    return `<g class="${cls}" data-r="${p.r}"><rect class="box" x="${bx}" y="${by}" width="${bw}" height="${bh}" rx=".4"/>${pads}${label}</g>`;
  });
  // las piezas del paso encima, para que su etiqueta no quede tapada
  const order = B.parts.map((p, i) => [on.has(p.r) ? 1 : 0, i]).sort((a, b) => a[0] - b[0]).map(x => fps[x[1]]).join('');
  return `<svg class="map" viewBox="-1.5 -1.5 ${B.w + 3} ${B.h + 3}" role="img" aria-label="Mapa de la placa con las piezas de este paso"><rect class="outline" x="0" y="0" width="${B.w}" height="${B.h}" rx="3"/>${order}</svg>`;
}

function bag(l) {
  if (!l.later.length) return '<span class="bag last">Última vez: guarda la bolsa</span>';
  const s = l.later.length === 1 ? `el paso ${l.later[0]}` : `los pasos ${l.later.slice(0, -1).join(', ')} y ${l.later.at(-1)}`;
  return `<span class="bag">Vuelve en ${s}</span>`;
}

function render() {
  document.getElementById('prep').innerHTML = DATA.prep.map(p => `<div><b>${esc(p.t)}</b><p>${esc(p.d)}</p></div>`).join('');
  document.getElementById('stages').innerHTML = DATA.stages.map((st, i) => {
    const refs = st.lines.flatMap(l => l.refs);
    const tag = st.kind === 'mano' ? '<span class="tag hand">A mano</span>' : '<span class="tag">Sobre la pasta</span>';
    const lines = st.lines.map((l, j) => `<li class="ln" data-line="${i}-${j}">
        <input type="checkbox" aria-label="${esc(l.label)}: todas colocadas">
        <div class="ln-main">
          <div class="ln-top"><span class="val">${esc(l.label)}</span>
            <span class="meta">${esc(l.kind)} · ${esc(l.pkg)} · <span class="code">${esc(l.mpn)}</span></span>
            <span class="qty">× ${l.refs.length}</span>${bag(l)}</div>
          <div class="chips">${l.refs.map(r => `<button type="button" class="chip" data-r="${r}" aria-pressed="false">${r}</button>`).join('')}</div>
          ${l.note ? `<div class="note">${esc(l.note)}</div>` : ''}
        </div></li>`).join('');
    return `<section class="stage" id="st-${st.id}">
      <div class="stage-side">${map(refs)}
        <div class="legend"><span><i style="background:var(--accent)"></i>este paso</span><span><i style="background:var(--done)"></i>colocada</span><span><i style="border:1px solid var(--pad)"></i>cara de abajo</span></div></div>
      <div>
        <div class="stage-head"><span class="step">${i + 1}</span><h2>${esc(st.title)}</h2>${tag}<span class="where">${esc(st.where)}</span><span class="stage-count" data-count="${i}"></span></div>
        <p class="tip">${esc(st.tip)}</p>
        <ul class="lines">${lines}</ul>
      </div></section>`;
  }).join('');
  const base = DATA.stages.length;
  document.getElementById('checks').innerHTML = DATA.checks.map((c, i) => `<section class="chk" id="ck-${c.id}">
      <div class="stage-head"><span class="step">${base + i + 1}</span><h2>${esc(c.title)}</h2><span class="tag hand">${esc(c.tag)}</span><span class="stage-count" data-ccount="${c.id}"></span></div>
      <p class="tip">${esc(c.tip)}</p>
      <ul>${c.items.map((it, j) => `<li data-k="t:${c.id}:${j}"><label><input type="checkbox"><span>${esc(it.t)}</span>${it.e ? `<span class="exp">${esc(it.e)}</span>` : '<span></span>'}</label></li>`).join('')}</ul>
    </section>`).join('');
  document.getElementById('skip').innerHTML = DATA.skip.map(s => `<li><span class="mono">${s.ref}</span> · ${esc(s.val)}: ${esc(s.why)}</li>`).join('');
  document.getElementById('material').innerHTML = DATA.material.map(m => `<li>${esc(m)}</li>`).join('');
  refresh();
}

function refresh() {
  document.querySelectorAll('.chip').forEach(c => { const ok = done.has(c.dataset.r); c.classList.toggle('ok', ok); c.setAttribute('aria-pressed', ok); });
  document.querySelectorAll('svg.map .fp').forEach(g => g.classList.toggle('ok', done.has(g.dataset.r)));
  let all = 0;
  DATA.stages.forEach((st, i) => {
    let n = 0, total = 0;
    st.lines.forEach((l, j) => {
      const k = l.refs.filter(r => done.has(r)).length;
      n += k; total += l.refs.length;
      const li = document.querySelector(`[data-line="${i}-${j}"]`);
      const box = li.querySelector('input');
      box.checked = k === l.refs.length;
      box.indeterminate = k > 0 && k < l.refs.length;
      li.classList.toggle('done', k === l.refs.length);
    });
    all += n;
    document.querySelector(`[data-count="${i}"]`).textContent = `${n} / ${total}`;
    document.getElementById(`st-${st.id}`).classList.toggle('complete', n === total);
  });
  let chk = 0;
  DATA.checks.forEach(c => {
    let n = 0;
    c.items.forEach((_, j) => {
      const k = `t:${c.id}:${j}`, li = document.querySelector(`[data-k="${k}"]`), ok = done.has(k);
      li.querySelector('input').checked = ok; li.classList.toggle('done', ok); n += ok;
    });
    chk += n;
    document.querySelector(`[data-ccount="${c.id}"]`).textContent = `${n} / ${c.items.length}`;
    document.getElementById(`ck-${c.id}`).classList.toggle('complete', n === c.items.length);
  });
  document.getElementById('count').textContent = `${all} / ${DATA.total} piezas`;
  document.getElementById('meter').style.width = `${(100 * all / DATA.total).toFixed(1)}%`;
  document.getElementById('count2').textContent = `${chk} / ${nChecks} pruebas`;
  document.getElementById('meter2').style.width = `${(100 * chk / nChecks).toFixed(1)}%`;
}

document.addEventListener('click', e => {
  const chip = e.target.closest('.chip');
  if (!chip) return;
  const r = chip.dataset.r;
  done.has(r) ? done.delete(r) : done.add(r);
  save(); refresh();
});
document.addEventListener('change', e => {
  const li = e.target.closest('.ln');
  if (li) {
    const [i, j] = li.dataset.line.split('-').map(Number);
    DATA.stages[i].lines[j].refs.forEach(r => e.target.checked ? done.add(r) : done.delete(r));
  } else {
    const t = e.target.closest('[data-k]');
    if (!t) return;
    e.target.checked ? done.add(t.dataset.k) : done.delete(t.dataset.k);
  }
  save(); refresh();
});
function hot(e, on) {
  const chip = e.target.closest && e.target.closest('.chip');
  if (!chip) return;
  document.querySelectorAll(`svg.map .fp[data-r="${chip.dataset.r}"]`).forEach(g => g.classList.toggle('hot', on));
}
document.addEventListener('mouseover', e => hot(e, true));
document.addEventListener('mouseout', e => hot(e, false));
document.addEventListener('focusin', e => hot(e, true));
document.addEventListener('focusout', e => hot(e, false));

const reset = document.getElementById('reset');
let armed = null;
reset.addEventListener('click', () => {
  if (!armed) {
    reset.textContent = 'Pulsa otra vez para borrar'; reset.classList.add('danger');
    armed = setTimeout(() => { armed = null; reset.textContent = 'Empezar de cero'; reset.classList.remove('danger'); }, 4000);
    return;
  }
  clearTimeout(armed); armed = null;
  reset.textContent = 'Empezar de cero'; reset.classList.remove('danger');
  done = new Set(); save(); refresh();
});

render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
