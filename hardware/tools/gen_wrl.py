"""Modelos 3D sencillos (VRML, cajas) para piezas sin modelo en KiCad ni en EasyEDA.

Sirven para comprobar alturas y huecos en el visor 3D de KiCad (no se exportan a STEP).
Coordenadas en mm referidas al ORIGEN DE LA HUELLA, con Y hacia abajo como en el editor de PCB.
KiCad lee los .wrl en unidades de 0,1" (2,54 mm) y con Y hacia arriba: la conversión se hace aquí.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "WanptekWifiBridge", "3d"))
U = 2.54


def box(x1, y1, x2, y2, z1, z2, rgb):
    cx, cy, cz = (x1 + x2) / 2 / U, -(y1 + y2) / 2 / U, (z1 + z2) / 2 / U
    sx, sy, sz = abs(x2 - x1) / U, abs(y2 - y1) / U, abs(z2 - z1) / U
    return ("Transform { translation %.4f %.4f %.4f children Shape { appearance Appearance { material "
            "Material { diffuseColor %.2f %.2f %.2f } } geometry Box { size %.4f %.4f %.4f } } }\n"
            % (cx, cy, cz, rgb[0], rgb[1], rgb[2], sx, sy, sz))


def write(name, boxes):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + ".wrl"), "w", encoding="utf-8", newline="\n") as f:
        f.write("#VRML V2.0 utf8\n" + "".join(boxes))
    print("escrito", name + ".wrl")


def main():
    # Relé Song Chuan 832A-1A: cuerpo en T de 27,5 x 32,2 x 20,4 mm (datasheet serie 832, págs. 168/170),
    # en la vista superior de NUESTRA huella: parte ancha x -22,7..4,8 / y -2,5..15,1; estrecha x -20..0 / y 15,1..29,7
    blue = (0.15, 0.3, 0.75)
    write("Relay_SongChuan_832A-1A", [box(-22.7, -2.5, 4.8, 15.1, 0, 20.4, blue),
                                      box(-20.0, 15.1, 0.0, 29.7, 0, 20.4, blue)])
    # Bobina DDY SFE4030A: 4,0 x 4,0 x 3,0 mm centrada
    write("L_DDY_SFE4030A", [box(-2.0, -2.0, 2.0, 2.0, 0, 3.0, (0.2, 0.2, 0.2))])
    # Shunt Bourns CSS4J-4026 (4026 = 10,2 x 6,6 mm, ~1 mm de alto): placa metálica + dos terminales
    metal, cu = (0.75, 0.75, 0.78), (0.85, 0.55, 0.3)
    write("R_Shunt_4026", [box(-2.6, -3.3, 2.6, 3.3, 0, 0.9, metal),
                           box(-5.1, -3.3, -2.6, 3.3, 0, 1.0, cu), box(2.6, -3.3, 5.1, 3.3, 0, 1.0, cu)])
    # Shunt Bourns CRE2512 (6,4 x 3,2 x 0,9 mm, terminales de 2,0 mm)
    write("R_Shunt_2512", [box(-1.2, -1.6, 1.2, 1.6, 0, 0.9, (0.1, 0.1, 0.1)),
                           box(-3.2, -1.6, -1.2, 1.6, 0, 0.9, cu), box(1.2, -1.6, 3.2, 1.6, 0, 0.9, cu)])


if __name__ == "__main__":
    main()
