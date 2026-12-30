#!/usr/bin/env python3
"""Avisa cuando la portada de una municipalidad queda en espera (la usa actualizar-municipal.yml).

Uso: python herramientas/avisar_lecturas.py [--mostrar]     (--mostrar: solo dice qué haría)

Lee <slug>/dia/estado_portal.json de cada entidad de municipios.json. Mientras haya portadas pendientes mantiene UN aviso
(issue) asignado a la cuenta, y GitHub lo manda por correo:
- sin aviso abierto y con pendientes: lo abre;
- con aviso abierto y la lista cambió: actualiza el aviso, y comenta (nuevo correo) solo si entró alguna municipalidad;
- con aviso abierto y la misma lista: no hace nada;
- sin pendientes: lo cierra.
"""
import json
import os
import re
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ETIQUETA = "lecturas-pendientes"
MARCA = re.compile(r"<!-- pendientes:([\w,-]*) -->")


def pendientes(raiz=RAIZ):
    """[(slug, nombre, corte, motivo)] de las portadas que no se publicaron en la última actualización."""
    out = []
    with open(os.path.join(raiz, "herramientas", "municipios.json"), encoding="utf-8") as f:
        ms = json.load(f)
    for k, v in ms.items():
        slug = v.get("slug", k)
        p = os.path.join(raiz, slug, "dia", "estado_portal.json")
        if not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8") as f:
            e = json.load(f)
        if e.get("portal") == "pendiente":
            out.append((slug, v.get("nombre", slug), e.get("corte", ""), e.get("motivo", "")))
    return sorted(out)


def cuerpo(pend, sitio):
    filas = "\n".join(f"- **[{n}]({sitio}/{s}/)**: {m or 'sin motivo registrado'} (datos nuevos al {c})." for s, n, c, m in pend)
    return (f"Estas portadas siguen con su última versión aprobada mientras el día por día ya se actualizó:\n\n{filas}\n\n"
            "Si el motivo es la redacción de las lecturas, hay que revisarlas y aprobarlas. Si es otro, hay que revisar la corrida.\n"
            "Este aviso se cierra solo cuando todas se publiquen.\n\n"
            f"<!-- pendientes:{','.join(p[0] for p in pend)} -->\n")


def decidir(pend, abierto):
    """abierto: None o {'number', 'body'}. Devuelve (acción, slugs nuevos)."""
    hoy = [p[0] for p in pend]
    if not abierto:
        return ("abrir", hoy) if hoy else ("nada", [])
    if not hoy:
        return "cerrar", []
    m = MARCA.search(abierto.get("body") or "")
    antes = [x for x in m.group(1).split(",") if x] if m else []
    if antes == hoy:
        return "nada", []
    return "actualizar", [s for s in hoy if s not in antes]


def gh(*a, entrada=None):
    r = subprocess.run(["gh", *a], input=entrada, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"gh {' '.join(a[:2])}: {r.stderr.strip()[:300]}")
    return r.stdout


def main():
    duenio, repo = os.environ.get("GH_REPO", "AlcaldealdIA/AlcaldealdIA.github.io").split("/")
    pend = pendientes()
    texto = cuerpo(pend, f"https://{repo.lower()}")
    if "--mostrar" in sys.argv:
        print(texto if pend else "Sin portadas pendientes.")
        return
    ab = json.loads(gh("issue", "list", "--label", ETIQUETA, "--state", "open", "--json", "number,body", "--limit", "1"))
    ab = ab[0] if ab else None
    accion, nuevos = decidir(pend, ab)
    nombres = {s: n for s, n, _, _ in pend}
    titulo = "1 portada espera revisión" if len(pend) == 1 else f"{len(pend)} portadas esperan revisión"
    if accion == "abrir":
        subprocess.run(["gh", "label", "create", ETIQUETA, "--color", "FBCA04", "--description", "Portadas que esperan aprobación o revisión"], capture_output=True)
        gh("issue", "create", "--label", ETIQUETA, "--assignee", duenio, "--title", titulo, "--body-file", "-", entrada=texto)
    elif accion == "actualizar":
        gh("issue", "edit", str(ab["number"]), "--title", titulo, "--body-file", "-", entrada=texto)
        if nuevos:
            gh("issue", "comment", str(ab["number"]), "--body", "También quedó en espera: " + ", ".join(nombres[s] for s in nuevos) + ".")
    elif accion == "cerrar":
        gh("issue", "close", str(ab["number"]), "--comment", "Todas las portadas se publicaron. Aviso cerrado automáticamente.")
    print(f"Portadas pendientes: {len(pend)} · acción: {accion}")


if __name__ == "__main__":
    main()
