"""Genera los 12 datasets de prueba con su verdad esperada (esperado.json).

Los datos son sintéticos y con semilla fija: la respuesta correcta se conoce
de antemano. Ejecutar:  python tests/datasets/generar.py
R5 (500.000 filas) no se guarda: lo genera la prueba de rendimiento.
"""

from __future__ import annotations

import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

CARPETA = Path(__file__).parent
rng = np.random.default_rng(7)
random.seed(7)


def miles_co(valor: float) -> str:
    return f"{valor:,.0f}".replace(",", ".")


def guardar_esperado(nombre: str, esperado: dict) -> None:
    (CARPETA / f"{nombre}.esperado.json").write_text(
        json.dumps(esperado, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- A1 ventas
def a1_ventas_co() -> None:
    n = 5000
    inicio = date(2025, 9, 1)
    dias = []
    while len(dias) < n:
        d = inicio + timedelta(days=int(rng.integers(0, 426)))  # sep-2025 a oct-2026
        if not (d.year == 2026 and d.month == 3):  # marzo 2026 sin ventas: un hueco
            dias.append(d)
    dias.sort()
    ciudades = rng.choice(["Bogotá", "Medellín", "Cali", "Barranquilla", "Bucaramanga", "Pereira"],
                          n, p=[0.35, 0.22, 0.18, 0.12, 0.08, 0.05])
    productos = rng.choice(["Café 500 g", "Café 250 g", "Termo", "Molino", "Filtro", "Taza"], n)
    cantidad = rng.integers(1, 6, n)
    precio = {"Café 500 g": 28000, "Café 250 g": 16000, "Termo": 45000, "Molino": 120000,
              "Filtro": 9000, "Taza": 18000}
    valor = np.array([precio[p] * c for p, c in zip(productos, cantidad)])
    canal = rng.choice(["tienda", "web", "WEB ", "Tienda"], n, p=[0.5, 0.3, 0.1, 0.1])
    filas = ["Factura;Fecha;Ciudad;Producto;Cantidad;Valor venta;Canal"]
    for i in range(n):
        filas.append(f"FV-{10000 + i};{dias[i]:%d/%m/%Y};{ciudades[i]};{productos[i]};"
                     f"{cantidad[i]};${miles_co(valor[i])};{canal[i]}")
    (CARPETA / "A1_ventas_co.csv").write_bytes("\n".join(filas).encode("cp1252"))
    guardar_esperado("A1_ventas_co", {
        "tipos": {"factura": "identificador", "fecha": "fecha", "ciudad": "categorico",
                  "producto": "categorico", "cantidad": "numerico_discreto",
                  "valor_venta": "monetario", "canal": "categorico"},
        "separador": ";", "codificacion": "cp1252",
        "hechos": {"suma_valor_venta": int(valor.sum()), "filas": n,
                   "categorias_canal_tras_agrupar": 2},
    })


# ----------------------------------------------------------- A2 ventas Excel
def a2_ventas_excel() -> None:
    n = 400
    fechas = [datetime(2026, 1, 1) + timedelta(days=int(d)) for d in sorted(rng.integers(0, 300, n))]
    region = rng.choice(["Norte", "Sur", "Centro", "Oriente"], n)
    vendedor = rng.choice(["V01", "V02", "V03", "V04", "V05", "V06", "V07"], n)
    unidades = rng.integers(1, 40, n)
    total = unidades * 25000
    tabla = pd.DataFrame({"Fecha pedido": fechas, "Región": region, "Vendedor": vendedor,
                          "Unidades": unidades, "Total ($)": total})
    ruta = CARPETA / "A2_ventas.xlsx"
    with pd.ExcelWriter(ruta, engine="openpyxl") as escritor:
        pd.DataFrame({"Notas": ["Hoja de apoyo", "sin datos"]}).to_excel(
            escritor, sheet_name="Notas", index=False)
        hoja = "Ventas 2026"
        pd.DataFrame([["Reporte de ventas 2026"], ["Generado por el ERP"], [None]]).to_excel(
            escritor, sheet_name=hoja, index=False, header=False)
        tabla.to_excel(escritor, sheet_name=hoja, index=False, startrow=3)
        pie = pd.DataFrame([["TOTAL", None, None, int(unidades.sum()), int(total.sum())]])
        pie.to_excel(escritor, sheet_name=hoja, index=False, header=False, startrow=4 + n)
    guardar_esperado("A2_ventas", {
        "hoja": "Ventas 2026", "filas_titulo": 3, "fila_total_quitada": True, "filas": n,
        "tipos": {"fecha_pedido": "fecha", "region": "categorico", "vendedor": "categorico",
                  "unidades": "numerico_discreto", "total": "monetario"},
        "hechos": {"suma_total": int(total.sum())},
    })


# ------------------------------------------------------------ A3 inglés ISO
def a3_sales_en() -> None:
    n = 800
    base = datetime(2026, 6, 1, 8)
    momentos = sorted(base + timedelta(minutes=int(m)) for m in rng.integers(0, 60 * 24 * 120, n))
    monto = np.round(rng.gamma(2.0, 600.0, n), 2)
    tienda = rng.choice(["Store A", "Store B", "Store C"], n)
    tabla = pd.DataFrame({
        "order_id": [f"ORD{i:06d}" for i in range(n)],
        "created_at": [m.strftime("%Y-%m-%dT%H:%M:%S") for m in momentos],
        "store": tienda,
        "amount": [f"{v:,.2f}" for v in monto],
        "discount_pct": rng.choice([0, 5, 10, 15], n),
    })
    tabla.to_csv(CARPETA / "A3_sales_en.csv", index=False)
    guardar_esperado("A3_sales_en", {
        "tipos": {"order_id": "identificador", "created_at": "fecha_hora", "store": "categorico",
                  "amount": "monetario", "discount_pct": "porcentaje"},
        "separador": ",", "hechos": {"suma_amount": round(float(monto.sum()), 2)},
    })


# ------------------------------------------------------------------- B1 PQR
PLANTILLAS = {
    "Demora en entrega": ["El pedido {n} lleva {d} días de retraso y nadie me da respuesta",
                          "Compré hace {d} días y todavía no llega mi pedido, escribo a {c}",
                          "Llevo esperando la entrega desde hace {d} días, muy mal servicio"],
    "Cobro indebido": ["Me cobraron dos veces la factura {n}, solicito la devolución",
                       "Aparece un cobro que no reconozco en mi tarjeta, llámenme al {t}",
                       "Me facturaron un valor mayor al acordado en el contrato"],
    "Producto defectuoso": ["El producto llegó roto y la caja estaba dañada",
                            "El equipo dejó de funcionar a los {d} días de uso",
                            "Recibí un artículo con defectos de fábrica, quiero el cambio"],
    "Felicitación": ["Excelente atención del asesor, resolvió todo muy rápido",
                     "Muy contenta con el servicio, el pedido llegó antes de lo esperado",
                     "Gracias por la amabilidad del equipo de soporte"],
    "Información": ["Quisiera saber los horarios de atención de la sede principal",
                    "¿Cómo puedo cambiar la dirección de entrega de mi pedido?",
                    "Necesito información sobre los planes y precios disponibles"],
}


def b1_pqr() -> None:
    n = 1500
    temas = rng.choice(list(PLANTILLAS), n, p=[0.32, 0.22, 0.2, 0.1, 0.16])
    tipo = {"Demora en entrega": "Queja", "Cobro indebido": "Reclamo",
            "Producto defectuoso": "Reclamo", "Felicitación": "Felicitación",
            "Información": "Petición"}
    descripciones, verdad = [], []
    for i, tema in enumerate(temas):
        plantilla = random.choice(PLANTILLAS[tema])
        descripciones.append(plantilla.format(
            n=f"P{100000 + i}", d=int(rng.integers(3, 40)), c=f"cliente{i}@correo.com",
            t=f"3{int(rng.integers(0, 3))}{int(rng.integers(10000000, 99999999))}"))
        verdad.append(tema)
    fechas = sorted(date(2026, 1, 1) + timedelta(days=int(d)) for d in rng.integers(0, 330, n))
    tabla = pd.DataFrame({
        "Radicado": [f"PQR-{2026}{i:05d}" for i in range(n)],
        "Fecha radicación": [f"{f:%Y-%m-%d}" for f in fechas],
        "Tipo": [tipo[t] for t in temas],
        "Canal": rng.choice(["Web", "Teléfono", "Correo", "Presencial"], n),
        "Descripción": descripciones,
    })
    tabla.to_csv(CARPETA / "B1_pqr.csv", index=False, encoding="utf-8")
    guardar_esperado("B1_pqr", {
        "tipos": {"radicado": "identificador", "fecha_radicacion": "fecha", "tipo": "categorico",
                  "canal": "categorico", "descripcion": "texto_libre"},
        "tema_verdadero_proporciones": pd.Series(verdad).value_counts(normalize=True).round(3).to_dict(),
        "contiene_personales_en_texto": True,
    })


# --------------------------------------------------------------- B2 encuesta
def b2_encuesta() -> None:
    n = 350
    escala = ["Muy malo", "Malo", "Regular", "Bueno", "Excelente"]
    calif = rng.choice([1, 2, 3, 4, 5], n, p=[0.05, 0.1, 0.2, 0.4, 0.25])
    comentarios = {
        1: "La atención fue pésima y nadie resolvió mi problema en la visita",
        2: "El servicio fue lento y el personal poco amable durante la atención",
        3: "Normal, nada especial que destacar de la visita a la sede",
        4: "Buena atención en general, aunque la espera fue algo larga",
        5: "Excelente servicio, el personal fue muy amable y rápido en todo",
    }
    tabla = pd.DataFrame({
        "Encuesta": range(1, n + 1),
        "Sede": rng.choice(["Norte", "Sur", "Centro"], n),
        "Calificación": calif,
        "NPS": np.clip(calif * 2 + rng.integers(-1, 2, n), 0, 10),
        "Percepción": [escala[c - 1] for c in calif],
        "Comentario": [comentarios[c] + f" ({i})" for i, c in enumerate(calif)],
    })
    tabla.to_excel(CARPETA / "B2_encuesta.xlsx", index=False)
    guardar_esperado("B2_encuesta", {
        "tipos": {"encuesta": "identificador", "sede": "categorico", "calificacion": "ordinal",
                  "nps": "ordinal", "percepcion": "ordinal", "comentario": "texto_libre"},
    })


# ------------------------------------------------------------------ R1 ruido
def r1_ruido() -> None:
    n = 600
    formatos = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"]
    filas = []
    for i in range(n):
        d = date(2026, 1, 1) + timedelta(days=int(rng.integers(0, 300)))
        valor = int(rng.integers(10, 900)) * 1000
        representaciones = [f"{valor}", f"${miles_co(valor)}", f"{miles_co(valor)},00"]
        filas.append({
            "": str(int(rng.integers(1, 100))),
            "fecha": d.strftime(formatos[i % 3]),
            "valor": random.choice(representaciones) if rng.random() > 0.04 else "error",
            "categoria": random.choice(["A", "b ", "A ", "B", "c"]),
            "comentario": random.choice(["ok", "revisar", "N/A", "-", "pendiente"]),
            "Unnamed: 5": "",
        })
    tabla = pd.DataFrame(filas)
    for columna in ["fecha", "valor", "categoria", "comentario", ""]:
        tabla.loc[rng.random(n) < 0.30, columna] = ""
    tabla = pd.concat([tabla, tabla.iloc[:25]], ignore_index=True)  # duplicados exactos
    tabla.to_csv(CARPETA / "R1_ruido.csv", index=False)
    guardar_esperado("R1_ruido", {
        "tipos": {"columna_1": "numerico_continuo", "fecha": "fecha", "valor": "monetario",
                  "categoria": "categorico", "comentario": "categorico", "columna_6": "vacia"},
        "duplicados_exactos_minimo": 25,
        "no_cae": True,
    })


# ---------------------------------------------------------------- R2 JSON
def r2_json() -> None:
    pedidos = []
    for i in range(300):
        pedidos.append({
            "id": f"PED-{i:04d}",
            "fecha": f"2026-{int(rng.integers(1, 13)):02d}-{int(rng.integers(1, 29)):02d}",
            "cliente": {"ciudad": random.choice(["Bogotá", "Cali", "Medellín"]),
                        "segmento": random.choice(["hogar", "empresa"])},
            "items": [{"sku": "X", "cant": 1}] * int(rng.integers(1, 5)),
            "total": int(rng.integers(20, 500)) * 1000,
        })
    (CARPETA / "R2_pedidos.json").write_text(
        json.dumps({"meta": {"origen": "api"}, "data": pedidos}, ensure_ascii=False), encoding="utf-8")
    guardar_esperado("R2_pedidos", {
        "tipos": {"id": "identificador", "fecha": "fecha", "cliente_ciudad": "categorico",
                  "cliente_segmento": "categorico", "n_items": "numerico_discreto",
                  "total": "monetario"},
    })


# --------------------------------------------------------------- R3 solo texto
def r3_solo_texto() -> None:
    textos = []
    for i in range(120):
        tema = random.choice(list(PLANTILLAS))
        cierre = random.choice(["", " Espero respuesta pronto.", " Gracias.", " Es la segunda vez.",
                                " Por favor revisen.", " Quedo atento."])
        textos.append(random.choice(PLANTILLAS[tema]).format(
            n=f"P{1000 + i}", d=int(rng.integers(2, 30)), c=f"usuario{i}@y.co",
            t=f"30{int(rng.integers(10000000, 99999999))}") + cierre)
    pd.DataFrame({"opinion": textos}).to_csv(CARPETA / "R3_solo_texto.csv", index=False)
    guardar_esperado("R3_solo_texto", {"tipos": {"opinion": "texto_libre"}})


# ---------------------------------------------------------------- R4 pequeño
def r4_pequeno() -> None:
    pd.DataFrame({
        "mes": ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08"],
        "ingresos": [120, 135, 128, 150, 149, 160, 158, 171],
        "area": ["A", "B", "A", "B", "A", "B", "A", "B"],
    }).to_csv(CARPETA / "R4_pequeno.csv", index=False)
    guardar_esperado("R4_pequeno", {"tipos": {"mes": "fecha", "ingresos": "monetario",
                                              "area": "categorico"}})


# ----------------------------------------------------------------- R6 nómina
def r6_nomina() -> None:
    n = 200
    nombres = ["Ana", "Luis", "Carlos", "María", "Jorge", "Paula", "Diana", "Andrés", "Sofía", "Juan"]
    apellidos = ["Gómez", "Rodríguez", "López", "Martínez", "Pérez", "García", "Torres", "Ramírez"]
    tabla = pd.DataFrame({
        "Cédula": [str(int(rng.integers(10_000_000, 1_200_000_000))) for _ in range(n)],
        "Nombre completo": [f"{random.choice(nombres)} {random.choice(apellidos)} {random.choice(apellidos)}"
                            for _ in range(n)],
        "Correo": [f"empleado{i}@empresa.co" for i in range(n)],
        "Celular": [f"3{int(rng.integers(0, 3))}{int(rng.integers(10_000_000, 99_999_999))}" for _ in range(n)],
        "Cargo": rng.choice(["Operario", "Analista", "Coordinador", "Auxiliar"], n),
        "Salario": [f"${miles_co(v)}" for v in rng.choice([1_423_500, 2_100_000, 3_800_000, 1_750_000], n)],
        "Fecha ingreso": [f"{date(2018, 1, 1) + timedelta(days=int(d)):%d/%m/%Y}"
                          for d in rng.integers(0, 3000, n)],
    })
    tabla.to_csv(CARPETA / "R6_nomina.csv", index=False, sep=";", encoding="utf-8")
    guardar_esperado("R6_nomina", {
        "tipos": {"cedula": "identificador", "nombre_completo": "categorico", "correo": "categorico",
                  "celular": "identificador", "cargo": "categorico", "salario": "monetario",
                  "fecha_ingreso": "fecha"},
        "personales": {"cedula": "documento", "nombre_completo": "nombre", "correo": "correo",
                       "celular": "telefono"},
    })


# ---------------------------------------------------------------- R7 sensores
def r7_sensores() -> None:
    n = 2880
    inicio = datetime(2026, 11, 1)
    momentos = [inicio + timedelta(minutes=30 * i) for i in range(n)]
    temperatura = 20 + 4 * np.sin(np.arange(n) / 48 * 2 * np.pi) + rng.normal(0, 0.5, n)
    pd.DataFrame({
        "timestamp": [m.strftime("%Y-%m-%d %H:%M") for m in momentos],
        "temperatura": [f"{t:.2f}" for t in temperatura],
        "sensor": rng.choice(["S1", "S2", "S3"], n),
    }).to_csv(CARPETA / "R7_sensores.csv", index=False)
    guardar_esperado("R7_sensores", {
        "tipos": {"timestamp": "fecha_hora", "temperatura": "numerico_continuo", "sensor": "categorico"},
        "aditiva": {"temperatura": False},
    })


def r5_grande(n: int = 500_000) -> pd.DataFrame:
    """Dataset de rendimiento; no se guarda en el repositorio."""
    return pd.DataFrame({
        "id": np.arange(n).astype(str),
        "fecha": pd.to_datetime("2025-01-01") + pd.to_timedelta(rng.integers(0, 600, n), unit="D"),
        "categoria": rng.choice(list("ABCDEFG"), n),
        "valor": rng.integers(1000, 100000, n),
    }).assign(fecha=lambda t: t["fecha"].dt.strftime("%Y-%m-%d"))


if __name__ == "__main__":
    for generador in (a1_ventas_co, a2_ventas_excel, a3_sales_en, b1_pqr, b2_encuesta, r1_ruido,
                      r2_json, r3_solo_texto, r4_pequeno, r6_nomina, r7_sensores):
        generador()
        print("listo:", generador.__name__)
