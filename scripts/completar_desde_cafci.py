#!/usr/bin/env python3
"""Recalcula volatilidad, rendimiento 7 días e YTD del Weekly con la API CAFCI.

Uso:
    python3 scripts/completar_desde_cafci.py <index.html> [--probar]

Toma el index.html que generó la macro y reemplaza, para todos los fondos, los
campos `vol`, `r7d` e `ytd` del bloque FONDOS con valores calculados sobre el
valor de cuotaparte de la API CAFCI (https://cafci.vercel.app). El resto del
archivo no se toca. Con --probar muestra los cambios sin guardar.

Criterios (los mismos que usa 1816 y que se acordaron para el Weekly):
  - Clase de referencia de cada fondo (la que 1816 usa para rankings), en la
    moneda de la clase: los fondos en dólares quedan en dólares.
  - Rendimiento 7D = cuotaparte al cierre / cuotaparte 7 días corridos antes - 1.
    YTD = cuotaparte al cierre / cuotaparte al 31/12 del año anterior - 1.
    La base es el último valor disponible a esa fecha (igual que 1816).
  - Volatilidad = desvío poblacional de los últimos 21 retornos diarios
    disponibles hasta el cierre, anualizado con raíz de 252.
  - Todo en porcentaje (5.3 = 5,3%), como lo escribe la macro.

Código de salida:
    0  listo (o sin cambios)
    2  no se pudo completar: el archivo queda como estaba y se publica con los
       datos de la macro (avisar al usuario)
"""
import csv
import datetime as dt
import io
import json
import math
import re
import statistics
import sys
import urllib.parse
import urllib.request

API = "https://cafci.vercel.app/api/"
VENTANA_VOL = 21

# Nombre del fondo en el Weekly (NombreCanonico de map_Fondos) -> código CNV.
# Si la macro agrega un fondo nuevo, sumarlo acá. El código se busca en
# https://cafci.vercel.app/api/catalogo?buscar=<nombre>
CODIGO_CNV = {
    "Balanz Abierto Infraestructura": "1155",
    "Balanz Abierto Pymes": "690",
    "Balanz Acciones": "786",
    "Balanz Ahorro Corto Plazo": "684",
    "Balanz Corporativo (Ahorro en Dólares)": "876",
    "Balanz Crecimiento": "1526",
    "Balanz Crédito Privado": "1294",
    "Balanz Desarrollo": "1404",
    "Balanz Dólar Corto Plazo (Estrategia I)": "1212",
    "Balanz Dólar Linked": "638",
    "Balanz Equity Selection": "1258",
    "Balanz Inflation Linked": "945",
    "Balanz Latam (Estrategia III)": "1443",
    "Balanz Latam ex Argentina (Sudamericano)": "972",
    "Balanz Lecaps": "1120",
    "Balanz Long Pesos": "1043",
    "Balanz Money Market": "1152",
    "Balanz Money Market USD": "1549",
    "Balanz ONs (Performance III)": "1121",
    "Balanz Renta Fija Opportunity": "946",
    "Balanz Renta Mixta (Retorno Total)": "632",
    "Balanz Soberano (Renta Fija en Dólares)": "908",
    "Balanz Soja": "1254",
    "Balanz Renta Fija Global": "1680",
    "Balanz Global Equity": "1681",
    "Balanz Latam Selection": "1255",
}


class Falla(Exception):
    pass


def api(ruta, **params):
    url = API + ruta + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "weekly-fondos"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.read().decode("utf-8-sig")
    except Exception as e:
        raise Falla("No se pudo consultar la API CAFCI (%s): %s" % (ruta, e))


def num(x):
    return "null" if x is None else "%.10g" % x


def fmt(x, dec=2):
    return "-" if x is None else ("%." + str(dec) + "f") % x


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    probar = "--probar" in sys.argv
    if len(args) != 1:
        print(__doc__)
        return 2
    ruta = args[0]
    crudo = open(ruta, "rb").read()
    bom = crudo.startswith(b"\xef\xbb\xbf")
    texto = crudo.decode("utf-8-sig")

    m = re.search(r'const REPORT_DATE = "(\d{2})/(\d{2})/(\d{4})"', texto)
    if not m:
        raise Falla("No se encontró REPORT_DATE en el archivo.")
    cierre = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))

    lineas = {}
    for linea in texto.splitlines():
        n = re.match(r'\s*\{nombre:"([^"]+)"', linea)
        if n:
            lineas[n.group(1)] = linea
    faltan = [n for n in lineas if n not in CODIGO_CNV]
    if faltan:
        raise Falla("Fondos sin código CNV en el script (agregarlos a CODIGO_CNV): " + ", ".join(faltan))

    estado = json.loads(api("estado"))
    ultima = dt.date.fromisoformat(estado["ultima_planilla"])
    if ultima < cierre:
        raise Falla("La API CAFCI llega hasta el %s y el cierre del Weekly es el %s: todavía no está la planilla del cierre."
                    % (ultima.strftime("%d/%m/%Y"), cierre.strftime("%d/%m/%Y")))

    codigos = ",".join(sorted(set(CODIGO_CNV[n] for n in lineas)))
    # clase de referencia de cada fondo
    ref = {}
    for r in csv.DictReader(io.StringIO(api("rendimientos", codigo=codigos, moneda="original", formato="csv"))):
        if r.get("cuota_referencia") == "1":
            ref[r["codigo_cnv"]] = (r["codigo_cafci"], r["cuota"], r["moneda_clase"])
    # serie de cuotaparte (la API usa la clase de referencia de cada fondo)
    desde = dt.date(cierre.year - 1, 12, 1)
    serie = {}
    for r in csv.DictReader(io.StringIO(api("vcp", codigo=codigos, desde=desde.isoformat(), hasta=cierre.isoformat(),
                                            moneda="original", formato="csv"))):
        try:
            v = float(r["valor"])
        except ValueError:
            continue
        if v > 0:
            serie.setdefault(r["codigo_cafci"], {})[dt.date.fromisoformat(r["fecha"])] = v

    def valor_a(s, fecha):
        f = [d for d in s if d <= fecha]
        return s[max(f)] if f else None

    filas, avisos = [], []
    nuevo_texto = texto
    for nombre, linea in lineas.items():
        cnv = CODIGO_CNV[nombre]
        if cnv not in ref:
            avisos.append("%s: la API no devolvió la clase de referencia; queda el dato de la macro." % nombre)
            continue
        clase, cuota, moneda = ref[cnv]
        s = serie.get(clase, {})
        if cierre not in s:
            avisos.append("%s (%s): sin cuotaparte al %s; queda el dato de la macro." % (nombre, cuota, cierre.strftime("%d/%m/%Y")))
            continue
        v0 = s[cierre]
        b7 = valor_a(s, cierre - dt.timedelta(days=7))
        bytd = valor_a(s, dt.date(cierre.year - 1, 12, 31))
        r7d = (v0 / b7 - 1) * 100 if b7 else None
        ytd = (v0 / bytd - 1) * 100 if bytd else None
        fechas = sorted(d for d in s if d <= cierre)[-(VENTANA_VOL + 1):]
        vol = None
        if len(fechas) == VENTANA_VOL + 1:
            ret = [s[fechas[i]] / s[fechas[i - 1]] - 1 for i in range(1, len(fechas))]
            vol = statistics.pstdev(ret) * math.sqrt(252) * 100
        else:
            avisos.append("%s: menos de %d retornos para la volatilidad; queda vacía." % (nombre, VENTANA_VOL))

        ant = {}
        nueva = linea
        for campo, valor in (("vol", vol), ("r7d", r7d), ("ytd", ytd)):
            mm = re.search(r",%s:([^,}]+)" % campo, nueva)
            if not mm:
                raise Falla("No se encontró el campo %s en la fila de %s." % (campo, nombre))
            ant[campo] = None if mm.group(1) == "null" else float(mm.group(1))
            nueva = nueva[:mm.start(1)] + num(valor) + nueva[mm.end(1):]
        nuevo_texto = nuevo_texto.replace(linea, nueva, 1)
        filas.append((nombre, cuota, moneda, ant, {"vol": vol, "r7d": r7d, "ytd": ytd}))

    # salida
    print("Cierre %s | API CAFCI al %s | ventana de volatilidad: %d retornos"
          % (cierre.strftime("%d/%m/%Y"), ultima.strftime("%d/%m/%Y"), VENTANA_VOL))
    print("\n| Fondo | Clase | Volatilidad | 7 días | YTD |\n|---|---|---|---|---|")
    for nombre, cuota, moneda, a, b in filas:
        celdas = []
        for c in ("vol", "r7d", "ytd"):
            dif = a[c] is not None and b[c] is not None and abs(a[c] - b[c]) >= 0.005
            igual = a[c] is None and b[c] is None or not dif and a[c] is not None and b[c] is not None
            celdas.append(fmt(b[c]) if igual else "%s → %s" % (fmt(a[c]), fmt(b[c])))
        print("| %s | %s (%s) | %s |" % (nombre, cuota.split(" - ")[-1], moneda, " | ".join(celdas)))
    for a in avisos:
        print("AVISO: " + a)

    if nuevo_texto == texto:
        print("\nSin cambios.")
        return 0
    if probar:
        print("\n(--probar: no se guardó nada)")
        return 0
    with open(ruta, "wb") as f:
        f.write((b"\xef\xbb\xbf" if bom else b"") + nuevo_texto.encode("utf-8"))
    print("\nGuardado en %s." % ruta)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Falla as e:
        print("NO SE COMPLETÓ: %s\nEl archivo no se modificó." % e)
        sys.exit(2)
