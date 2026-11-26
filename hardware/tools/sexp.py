"""Parser / serializador mínimo de S-expressions de KiCad.

Representación: lista Python = nodo; str = átomo sin comillas; Q(str) = cadena entre comillas.
"""
import re


class Q(str):
    """Cadena que se escribe entre comillas."""


_TOKEN = re.compile(r'\s*(\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+)', re.S)


def parse(text):
    stack, cur = [], []
    pos = 0
    n = len(text)
    while pos < n:
        m = _TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            raise ValueError("token inválido en %d" % pos)
        tok = m.group(1)
        pos = m.end()
        if tok == "(":
            stack.append(cur)
            cur = []
        elif tok == ")":
            done = cur
            cur = stack.pop()
            cur.append(done)
        elif tok.startswith('"'):
            cur.append(Q(tok[1:-1].replace('\\"', '"').replace("\\\\", "\\")))
        else:
            cur.append(tok)
    return cur[0] if len(cur) == 1 else cur


def _atom(a):
    if isinstance(a, Q):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(a, float):
        s = ("%.4f" % a).rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(a)


def dump(node, indent=0):
    """Serializa con el estilo de KiCad (tabuladores, átomos en la misma línea)."""
    if not isinstance(node, list):
        return _atom(node)
    tab = "\t" * indent
    head = [x for x in node if not isinstance(x, list)]
    kids = [x for x in node if isinstance(x, list)]
    if not kids:
        return "(" + " ".join(_atom(a) for a in head) + ")"
    if node[0] == "pts":  # (pts (xy ..) (xy ..)) en una línea
        return "(" + " ".join(_atom(a) for a in head) + " " + " ".join(dump(k) for k in kids) + ")"
    out = "(" + " ".join(_atom(a) for a in head)
    for k in kids:
        out += "\n" + tab + "\t" + dump(k, indent + 1)
    out += "\n" + tab + ")"
    return out


def find(node, key):
    for x in node:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def find_all(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def walk(node):
    yield node
    for x in node:
        if isinstance(x, list):
            yield from walk(x)
