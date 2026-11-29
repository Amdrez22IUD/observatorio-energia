"""Genera el informe ejecutivo de hallazgos desde la capa oro local."""
from datetime import date
from pathlib import Path
import re

import duckdb
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from dashboard.metrics import correlaciones_rezagadas
from src import config

BASE_DATOS = config.RAIZ / "data" / "observatorio.duckdb"
ARCHIVO_SALIDA = config.RAIZ / "docs" / "informe_final.pdf"
ANCHO, ALTO = letter
MARGEN = 48
AZUL = colors.HexColor("#124C70")
AZUL_CLARO = colors.HexColor("#56A6D8")
NARANJA = colors.HexColor("#E58A32")
VERDE = colors.HexColor("#3D8B68")
GRIS = colors.HexColor("#58636D")
GRILLA = colors.HexColor("#D9E0E5")
COLORES = [AZUL, NARANJA, VERDE, AZUL_CLARO, GRIS]


def _consulta(conexion, sql: str) -> pd.DataFrame:
    return conexion.execute(sql).fetchdf()


def _leer_metricas_calidad() -> tuple[dict[str, tuple[int, int, int]], int]:
    archivo = config.DIR_DOCS / "reporte_calidad.md"
    if not archivo.is_file():
        raise FileNotFoundError(
            f"No existe {archivo}. Ejecute primero `python -m src.transformar`."
        )

    filas = {}
    centinelas_nasa = 0
    seccion = ""
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        if linea.startswith("## "):
            seccion = linea[3:].strip()
            continue
        if not linea.startswith("|"):
            continue
        columnas = [valor.strip() for valor in linea.strip("|").split("|")]
        if (
            len(columnas) == 4
            and re.fullmatch(r"[\d,]+", columnas[1])
        ):
            filas[columnas[0]] = tuple(
                int(valor.replace(",", "")) for valor in columnas[1:]
            )
        if (
            seccion == "nasa_power_clima_diario"
            and len(columnas) >= 5
            and columnas[1] == "Valores vacíos no imputables"
            and re.fullmatch(r"[\d,]+", columnas[3])
        ):
            centinelas_nasa = int(columnas[3].replace(",", ""))
    if "EnerAndes" not in filas:
        raise ValueError(f"No se encontraron métricas de calidad en {archivo}.")
    return filas, centinelas_nasa


def _cargar_evidencia() -> dict[str, object]:
    if not BASE_DATOS.is_file():
        raise FileNotFoundError(
            f"No existe {BASE_DATOS}. Ejecute primero `python -m src.transformar`."
        )

    conexion = duckdb.connect(str(BASE_DATOS), read_only=True)
    try:
        hidro = _consulta(
            conexion,
            """
            select date_trunc('month', d.fecha)::date as mes,
                avg(h.porcentaje_util) * 100 as volumen
            from fact_hidrologia_diaria h
            join dim_fecha d using (fecha_id)
            where h.codigo_sistema = 'Sistema'
            group by 1 order by 1
            """,
        )
        mercado = _consulta(
            conexion,
            """
            with lluvia_estacion as (
                select date_trunc('month', d.fecha)::date as mes,
                    p.codigo_estacion, sum(p.precipitacion_mm) as lluvia
                from fact_precipitacion_diaria p
                join dim_fecha d using (fecha_id)
                group by 1, 2
            ),
            lluvia as (
                select mes, avg(lluvia) as precipitacion_mm
                from lluvia_estacion group by 1
            ),
            precios as (
                select date_trunc('month', d.fecha)::date as mes,
                    avg(m.precio_bolsa) as precio_bolsa_promedio,
                    avg(d.oni) as oni
                from fact_mercado_horario m
                join dim_fecha d using (fecha_id)
                group by 1
            )
            select p.mes, p.precio_bolsa_promedio, p.oni, l.precipitacion_mm
            from precios p left join lluvia l using (mes)
            order by p.mes
            """,
        )
        mezcla = _consulta(
            conexion,
            f"""
            select d.fase_enso,
                case
                    when upper(r.tipo) like '%HIDRAUL%' then 'Hidráulica'
                    when upper(r.tipo) like '%TERM%' then 'Térmica'
                    when upper(r.tipo) like '%SOLAR%' then 'Solar'
                    when upper(r.tipo) like '%EOL%' then 'Eólica'
                    else 'Otras'
                end as fuente,
                sum(g.generacion) as generacion
            from fact_generacion_recurso g
            join dim_fecha d using (fecha_id)
            join dim_recurso r using (codigo_recurso)
            where d.fecha between '{config.FECHA_INICIO}' and '{config.FECHA_FIN}'
            group by 1, 2
            order by 1, 2
            """,
        )
        demanda = _consulta(
            conexion,
            f"""
            select h.hora, avg(m.demanda) as demanda
            from fact_mercado_horario m
            join dim_fecha d using (fecha_id)
            join dim_hora h using (hora_id)
            where d.fecha between '{config.FECHA_INICIO}' and '{config.FECHA_FIN}'
            group by h.hora order by h.hora
            """,
        )
        ventas_tipo = _consulta(
            conexion,
            """
            select tipo_compra, sum(energia_kwh) as energia,
                sum(valor_cop) as valor_cop
            from fact_ventas_mensual group by 1 order by 1
            """,
        )
        ventas_municipio = _consulta(
            conexion,
            """
            select m.municipio,
                sum(v.energia_kwh) as energia_total,
                sum(case when v.tipo_compra = 'Bolsa'
                    then v.energia_kwh else 0 end) as energia_bolsa
            from fact_ventas_mensual v
            join dim_municipio m using (municipio_id)
            group by 1 order by energia_bolsa desc limit 6
            """,
        )
        hidro_enso = _consulta(
            conexion,
            """
            with volumen as (
                select date_trunc('month', d.fecha)::date as mes,
                    first(d.fase_enso order by d.fecha) as fase_enso,
                    avg(h.porcentaje_util) * 100 as volumen_pct
                from fact_hidrologia_diaria h
                join dim_fecha d using (fecha_id)
                where h.codigo_sistema = 'Sistema'
                group by 1
            ),
            generacion as (
                select date_trunc('month', d.fecha)::date as mes,
                    sum(g.generacion) as generacion
                from fact_generacion_recurso g
                join dim_fecha d using (fecha_id)
                join dim_recurso r using (codigo_recurso)
                where upper(r.tipo) like '%HIDRAUL%'
                group by 1
            )
            select v.fase_enso,
                avg(v.volumen_pct) as volumen_pct,
                avg(g.generacion) as generacion_mensual,
                count(*) as meses
            from volumen v join generacion g using (mes)
            group by 1 order by 1
            """,
        )
        cobertura = conexion.execute(
            """
            select
                (select min(fecha) from dim_fecha where fecha_id in
                    (select fecha_id from fact_mercado_horario)),
                (select max(fecha) from dim_fecha where fecha_id in
                    (select fecha_id from fact_mercado_horario)),
                (select min(periodo) from dim_mes),
                (select max(periodo) from dim_mes)
            """
        ).fetchone()
    finally:
        conexion.close()

    calidad, centinelas_nasa = _leer_metricas_calidad()
    return {
        "hidro": hidro,
        "mercado": mercado,
        "correlaciones": {
            lag: correlaciones_rezagadas(mercado, lag)
            for lag in range(7)
        },
        "mezcla": mezcla,
        "demanda": demanda,
        "ventas_tipo": ventas_tipo,
        "ventas_municipio": ventas_municipio,
        "hidro_enso": hidro_enso,
        "cobertura": cobertura,
        "calidad": calidad,
        "centinelas_nasa": centinelas_nasa,
    }


def _fmt(numero: float, decimales: int = 1) -> str:
    return f"{numero:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _parrafo(pdf, texto: str, x: float, arriba: float, ancho: float,
             tamano: int = 10, interlineado: int = 14) -> float:
    estilo = ParagraphStyle(
        "informe",
        fontName="Helvetica",
        fontSize=tamano,
        leading=interlineado,
        textColor=colors.HexColor("#25313A"),
    )
    parrafo = Paragraph(texto, estilo)
    _, alto = parrafo.wrap(ancho, ALTO)
    parrafo.drawOn(pdf, x, arriba - alto)
    return arriba - alto - 9


def _encabezado(pdf, pagina: int, seccion: str, titulo: str) -> float:
    pdf.setFillColor(AZUL)
    pdf.rect(0, ALTO - 12, ANCHO, 12, fill=1, stroke=0)
    pdf.setFillColor(GRIS)
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawString(MARGEN, ALTO - 34, seccion.upper())
    pdf.setFillColor(AZUL)
    pdf.setFont("Helvetica-Bold", 21)
    pdf.drawString(MARGEN, ALTO - 62, titulo)
    pdf.setStrokeColor(GRILLA)
    pdf.line(MARGEN, ALTO - 74, ANCHO - MARGEN, ALTO - 74)
    pdf.setFillColor(GRIS)
    pdf.setFont("Helvetica", 8)
    pdf.drawString(MARGEN, 25, "Observatorio Energía y Clima · EnerAndes · 2026")
    pdf.drawRightString(ANCHO - MARGEN, 25, f"{pagina} / 10")
    return ALTO - 92


def _grafica_lineas(pdf, x: float, y: float, ancho: float, alto: float,
                    etiquetas: list[str], series: list[tuple[str, list[float]]],
                    minimo: float, maximo: float, unidad: str = "") -> None:
    izquierda, abajo, arriba = 44, 38, 16
    px, py = x + izquierda, y + abajo
    pw, ph = ancho - izquierda - 12, alto - abajo - arriba
    pdf.setFont("Helvetica", 8)
    for paso in range(5):
        valor = minimo + (maximo - minimo) * paso / 4
        yy = py + ph * paso / 4
        pdf.setStrokeColor(GRILLA)
        pdf.line(px, yy, px + pw, yy)
        pdf.setFillColor(GRIS)
        pdf.drawRightString(px - 6, yy - 3, f"{valor:.0f}{unidad}")
    n = max(1, len(etiquetas) - 1)
    saltos = max(1, len(etiquetas) // 6)
    indices = list(range(0, len(etiquetas), saltos))
    if etiquetas and indices[-1] != len(etiquetas) - 1:
        indices.append(len(etiquetas) - 1)
    for indice in indices:
        xx = px + pw * indice / n
        pdf.setFillColor(GRIS)
        pdf.drawCentredString(xx, y + 18, etiquetas[indice])
    for numero, (nombre, valores) in enumerate(series):
        color = COLORES[numero % len(COLORES)]
        puntos = []
        for indice, valor in enumerate(valores):
            if pd.isna(valor):
                continue
            xx = px + pw * indice / n
            yy = py + ph * (float(valor) - minimo) / (maximo - minimo)
            puntos.append((xx, yy))
        pdf.setStrokeColor(color)
        pdf.setFillColor(color)
        pdf.setLineWidth(1.7)
        for anterior, actual in zip(puntos, puntos[1:]):
            pdf.line(anterior[0], anterior[1], actual[0], actual[1])
        for xx, yy in puntos:
            pdf.circle(xx, yy, 2.2, fill=1, stroke=0)
        leyenda_x = px + numero * 126
        pdf.rect(leyenda_x, y + 2, 8, 8, fill=1, stroke=0)
        pdf.setFont("Helvetica", 8)
        pdf.drawString(leyenda_x + 12, y + 2, nombre)


def _grafica_barras(pdf, x: float, y: float, ancho: float, alto: float,
                    etiquetas: list[str], series: list[tuple[str, list[float]]],
                    maximo: float, unidad: str = "") -> None:
    izquierda, abajo, arriba = 46, 48, 16
    px, py = x + izquierda, y + abajo
    pw, ph = ancho - izquierda - 12, alto - abajo - arriba
    pdf.setFont("Helvetica", 8)
    for paso in range(5):
        valor = maximo * paso / 4
        yy = py + ph * paso / 4
        pdf.setStrokeColor(GRILLA)
        pdf.line(px, yy, px + pw, yy)
        pdf.setFillColor(GRIS)
        pdf.drawRightString(px - 6, yy - 3, f"{valor:.0f}{unidad}")
    cantidad = max(1, len(etiquetas))
    grupo = pw / cantidad
    ancho_barra = min(18, grupo * 0.72 / max(1, len(series)))
    for grupo_indice, etiqueta in enumerate(etiquetas):
        pdf.setFillColor(GRIS)
        pdf.saveState()
        pdf.translate(px + grupo * (grupo_indice + 0.5), y + 16)
        pdf.rotate(25 if len(etiqueta) > 10 else 0)
        pdf.drawCentredString(0, 0, etiqueta)
        pdf.restoreState()
        for serie_indice, (nombre, valores) in enumerate(series):
            valor = float(valores[grupo_indice]) if grupo_indice < len(valores) else 0
            altura_barra = max(0, ph * valor / maximo)
            centro = px + grupo * (grupo_indice + 0.5)
            inicio = centro - (len(series) * ancho_barra) / 2
            bx = inicio + serie_indice * ancho_barra
            pdf.setFillColor(COLORES[serie_indice % len(COLORES)])
            pdf.rect(bx, py, ancho_barra - 2, altura_barra, fill=1, stroke=0)
    leyenda_y = y + 2
    cursor = px
    for numero, (nombre, _) in enumerate(series):
        pdf.setFillColor(COLORES[numero % len(COLORES)])
        pdf.rect(cursor, leyenda_y, 8, 8, fill=1, stroke=0)
        pdf.setFillColor(GRIS)
        pdf.setFont("Helvetica", 8)
        pdf.drawString(cursor + 12, leyenda_y, nombre)
        cursor += stringWidth(nombre, "Helvetica", 8) + 32


def _tabla(pdf, filas: list[list[str]], x: float, arriba: float,
           anchos: list[float]) -> float:
    tabla = Table(filas, colWidths=anchos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LEADING", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.35, GRILLA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#F3F6F8")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    _, alto = tabla.wrapOn(pdf, ANCHO - 2 * MARGEN, ALTO)
    tabla.drawOn(pdf, x, arriba - alto)
    return arriba - alto - 12


def _nueva_pagina(pdf, numero: int, seccion: str, titulo: str) -> float:
    y = _encabezado(pdf, numero, seccion, titulo)
    return y


def generar_informe(destino: Path = ARCHIVO_SALIDA) -> Path:
    datos = _cargar_evidencia()
    destino.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(destino), pagesize=letter, pageCompression=1)
    pdf.setTitle("Informe final de hallazgos - Observatorio Energía y Clima")
    pdf.setAuthor("Equipo Observatorio Energía y Clima")
    hidro = datos["hidro"]
    mercado = datos["mercado"]
    correlaciones = datos["correlaciones"]
    mezcla = datos["mezcla"]
    demanda = datos["demanda"]
    ventas_tipo = datos["ventas_tipo"]
    ventas_municipio = datos["ventas_municipio"]
    hidro_enso = datos["hidro_enso"]
    cobertura = datos["cobertura"]
    calidad = datos["calidad"]
    centinelas_nasa = datos["centinelas_nasa"]

    pdf.setFillColor(AZUL)
    pdf.rect(0, 0, ANCHO, ALTO, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(MARGEN, ALTO - 90, "OBSERVATORIO ENERGÍA Y CLIMA")
    pdf.setFont("Helvetica-Bold", 29)
    pdf.drawString(MARGEN, ALTO - 170, "Informe de hallazgos")
    pdf.setFont("Helvetica", 16)
    pdf.drawString(MARGEN, ALTO - 202, "Entrega final · Gerencia de EnerAndes")
    pdf.setStrokeColor(colors.HexColor("#8CC7E8"))
    pdf.setLineWidth(3)
    pdf.line(MARGEN, ALTO - 230, ANCHO - MARGEN, ALTO - 230)
    pdf.setFont("Helvetica", 11)
    pdf.drawString(
        MARGEN, ALTO - 265,
        f"Mercado y embalses: {cobertura[0]} a {cobertura[1]}",
    )
    pdf.drawString(
        MARGEN, ALTO - 283,
        f"Ventas EnerAndes: {cobertura[2]} a {cobertura[3]}",
    )
    pdf.drawString(MARGEN, ALTO - 301, f"Generado: {date.today().isoformat()}")
    pdf.setFillColor(colors.HexColor("#E8F2F8"))
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(MARGEN, ALTO - 360, "Resumen ejecutivo")
    energia_total = float(ventas_tipo["energia"].sum())
    bolsa = float(
        ventas_tipo.loc[ventas_tipo["tipo_compra"].eq("Bolsa"), "energia"].sum()
    )
    pct_bolsa = 100 * bolsa / energia_total if energia_total else 0
    mejor_oni_cubierta = max(
        range(7), key=lambda k: abs(correlaciones[k]["oni"][0] or 0)
    )
    precio_precio = correlaciones[mejor_oni_cubierta]["oni"][0]
    vol_min = hidro.loc[hidro["volumen"].idxmin()]
    texto = (
        f"En el periodo analizado, EnerAndes reportó {_fmt(energia_total / 1e9, 2)} TWh "
        f"de energía vendida; { _fmt(pct_bolsa, 1) } % correspondió a Bolsa y "
        f"{ _fmt(100 - pct_bolsa, 1) } % a Contrato. El volumen útil observado tuvo "
        f"un mínimo mensual de {_fmt(float(vol_min['volumen']), 1)} % en "
        f"{vol_min['mes']:%Y-%m}. La asociación lineal más alta entre ONI previo y "
        f"precio dentro de los rezagos 0–6 se observó a "
        f"{mejor_oni_cubierta} meses "
        f"(r={precio_precio:.2f}); no implica causalidad. La serie de embalses "
        "empieza en 2024 y la precipitación IDEAM en 2025, por lo que las "
        "comparaciones históricas y las decisiones de compra requieren datos adicionales."
    )
    _parrafo(pdf, texto, MARGEN, ALTO - 382, ANCHO - 2 * MARGEN, 11, 16)
    pdf.setFillColor(colors.HexColor("#8CC7E8"))
    pdf.setFont("Helvetica", 9)
    pdf.drawString(MARGEN, 34, "Fuentes: XM, IDEAM, NOAA ONI, NASA POWER y EnerAndes.")
    pdf.drawRightString(ANCHO - MARGEN, 34, "1 / 10")
    pdf.showPage()

    y = _nueva_pagina(pdf, 2, "Contexto y arquitectura", "Del dato a la decisión")
    y = _parrafo(
        pdf,
        "El observatorio integra ventas mensuales de EnerAndes, mercado eléctrico "
        "horario de XM y variables climáticas. Bronce conserva las respuestas de "
        "origen; plata normaliza, mide y valida con Pandera; oro organiza hechos y "
        "dimensiones en DuckDB/dbt. GitHub Actions automatiza extracción, "
        "transformación, pruebas y exportación Parquet.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    cajas = [
        ("FUENTES", "XM · IDEAM · NOAA\nNASA POWER · EnerAndes"),
        ("BRONCE", "Parquet original\ncon linaje"),
        ("PLATA", "Limpieza · Pandera\nCuarentena · métricas"),
        ("ORO", "DuckDB · dbt\nHechos + dimensiones"),
        ("ANÁLISIS", "Streamlit · SQL\nInforme gerencial"),
    ]
    x0 = MARGEN
    ancho_caja = (ANCHO - 2 * MARGEN - 24) / len(cajas)
    yy = y - 112
    for indice, (titulo, cuerpo) in enumerate(cajas):
        xx = x0 + indice * (ancho_caja + 6)
        pdf.setFillColor(colors.HexColor("#EEF4F7"))
        pdf.roundRect(xx, yy, ancho_caja, 78, 5, fill=1, stroke=0)
        pdf.setFillColor(AZUL)
        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawCentredString(xx + ancho_caja / 2, yy + 58, titulo)
        pdf.setFillColor(GRIS)
        pdf.setFont("Helvetica", 7)
        for renglon, linea in enumerate(cuerpo.split("\n")):
            pdf.drawCentredString(xx + ancho_caja / 2, yy + 39 - renglon * 12, linea)
        if indice < len(cajas) - 1:
            pdf.setStrokeColor(AZUL_CLARO)
            pdf.line(xx + ancho_caja, yy + 39, xx + ancho_caja + 5, yy + 39)
    y = yy - 28
    y = _parrafo(
        pdf,
        "<b>Fuentes y alcance.</b> XM aporta precio, demanda, generación, embalses, "
        "aportes y catálogo. IDEAM aporta precipitación y temperatura de estaciones "
        "de Antioquia. NOAA aporta ONI trimestral, asignado al mes central; NASA "
        "POWER aporta clima de un punto de referencia en Medellín. EnerAndes aporta "
        "ventas por municipio, segmento y modalidad. El dashboard muestra seis "
        "preguntas con filtros de fecha, ENSO, municipio y segmento.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    _parrafo(
        pdf,
        "<b>Unidad de análisis.</b> Las ventas son mensuales; precio, demanda y "
        "generación de XM son horarios; hidrología e IDEAM son diarios. La unión "
        "entre fuentes se hace mediante calendario y agregaciones, no implica que "
        "lluvia puntual represente una cuenca completa.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    pdf.showPage()

    y = _nueva_pagina(pdf, 3, "Calidad de datos", "Reglas, métricas y cuarentena")
    def calidad_tabla(clave: str) -> tuple[str, str, str]:
        recibido, plata, cuarentena = calidad[clave]
        return f"{recibido:,}", f"{plata:,}", f"{cuarentena:,}"

    energias = calidad_tabla("EnerAndes")
    demanda_xm = calidad_tabla("xm_demanda_horaria")
    generacion_xm = calidad_tabla("xm_generacion_recurso_horaria")
    recursos_xm = calidad_tabla("xm_listado_recursos")
    lluvia_ideam = calidad_tabla("ideam_precipitacion_diaria")
    temperatura_ideam = calidad_tabla("ideam_temperatura_diaria")
    nasa = calidad_tabla("nasa_power_clima_diario")
    oni = calidad_tabla("noaa_oni_mensual")
    filas_calidad = [
        ["Fuente / control", "Antes", "Después", "Resultado"],
        ["EnerAndes (4 hojas)", energias[0], energias[1],
         f"{energias[2]} en cuarentena"],
        ["XM: mercado horario", demanda_xm[0], demanda_xm[1],
         "Columnas por hora a filas"],
        ["XM: generación por recurso", generacion_xm[0], generacion_xm[1],
         "Columnas por hora a filas"],
        ["XM: catálogo de recursos", recursos_xm[0], recursos_xm[1],
         f"{recursos_xm[2]} en cuarentena"],
        ["IDEAM: precipitación", lluvia_ideam[0], lluvia_ideam[1],
         f"{lluvia_ideam[2]} en cuarentena"],
        ["IDEAM: temperatura", temperatura_ideam[0], temperatura_ideam[1],
         f"{temperatura_ideam[2]} en cuarentena"],
        ["NASA POWER", nasa[0], nasa[1],
         f"{centinelas_nasa} centinelas -999 como nulos"],
        ["NOAA ONI", oni[0], oni[1], f"{oni[2]} en cuarentena"],
    ]
    y = _tabla(pdf, filas_calidad, MARGEN, y, [190, 86, 90, 150])
    y = _parrafo(
        pdf,
        "<b>Reglas aplicadas.</b> Detección de encabezados y preámbulos; exclusión "
        "de totales y filas vacías; deduplicación; normalización de los formatos "
        "AAAA-MM, mar-24, 03/2024 y DD/MM/AAAA; conversión MWh a kWh; normalización "
        "de municipios y categorías; conversión de las 24 columnas de XM a filas "
        "horarias; tipado numérico y temporal; manejo explícito de nulos; "
        "asignación de ONI al mes central y clasificación ENSO; validación de "
        "rangos, llaves y tipos con Pandera.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    _parrafo(
        pdf,
        "<b>Cuarentena.</b> EnerAndes conserva "
        f"{energias[2]} filas con energía vacía, inválida "
        "o negativa y el motivo de rechazo. Las filas corregibles se normalizan; "
        "duplicados exactos y filas de total no se cuentan como ventas. En las "
        "demás fuentes no se reportaron filas en cuarentena en esta ejecución; "
        "los faltantes genuinos se preservan como nulos, no se imputan.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    pdf.showPage()

    y = _nueva_pagina(pdf, 4, "Pregunta de negocio 1", "Riesgo hídrico")
    y = _parrafo(
        pdf,
        "<b>Pregunta.</b> ¿Cómo ha evolucionado el volumen útil y cómo se compara "
        "con El Niño 2015–2016 y 2023–2024?",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    hidro_etiquetas = [fecha.strftime("%Y-%m") for fecha in hidro["mes"]]
    _grafica_lineas(
        pdf, MARGEN, y - 286, ANCHO - 2 * MARGEN, 254, hidro_etiquetas,
        [("Volumen útil mensual (%)", hidro["volumen"].astype(float).tolist())],
        0, 100, "%",
    )
    minimo = hidro.loc[hidro["volumen"].idxmin()]
    maximo = hidro.loc[hidro["volumen"].idxmax()]
    ultimo = hidro.iloc[-1]
    y -= 305
    y = _parrafo(
        pdf,
        f"Entre {hidro.iloc[0]['mes']:%Y-%m} y {ultimo['mes']:%Y-%m}, "
        f"el mínimo mensual fue "
        f"{_fmt(float(minimo['volumen']), 1)} % ({minimo['mes']:%Y-%m}) y el máximo "
        f"{_fmt(float(maximo['volumen']), 1)} % ({maximo['mes']:%Y-%m}). En "
        f"el promedio final fue {_fmt(float(ultimo['volumen']), 1)} % "
        f"en {ultimo['mes']:%Y-%m}. "
        "La caída observada en 2024 y la recuperación posterior justifican "
        "seguimiento mensual, pero no permiten comparar con eventos previos a 2024.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    _parrafo(
        pdf,
        "<b>Implicación.</b> Incorporar umbrales de alerta y escenarios de "
        "disponibilidad hídrica al monitoreo operativo. Para evaluar 2015–2016 y "
        "todo 2023 se necesita una serie histórica homogénea de embalses.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    pdf.showPage()

    y = _nueva_pagina(pdf, 5, "Pregunta de negocio 2", "Clima, ENSO y precio")
    y = _parrafo(
        pdf,
        "<b>Pregunta.</b> ¿Qué relación hay entre ONI, lluvia y precio de bolsa, "
        "y con cuántos meses de rezago se observa la mayor correlación?",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    rezagos = list(range(7))
    corr_oni = [correlaciones[k]["oni"][0] or 0 for k in rezagos]
    corr_lluvia = [
        correlaciones[k]["precipitacion"][0] or 0 for k in rezagos
    ]
    _grafica_lineas(
        pdf, MARGEN, y - 280, ANCHO - 2 * MARGEN, 246,
        [str(k) for k in rezagos],
        [("ONI", corr_oni), ("Precipitación", corr_lluvia)],
        -0.5, 0.5,
    )
    mejor_oni = max(
        rezagos,
        key=lambda k: abs(correlaciones[k]["oni"][0] or 0),
    )
    lluvia_validos = [
        k for k in rezagos if correlaciones[k]["precipitacion"][0] is not None
    ]
    mejor_lluvia = max(
        lluvia_validos,
        key=lambda k: abs(correlaciones[k]["precipitacion"][0] or 0),
    )
    y -= 300
    y = _parrafo(
        pdf,
        f"La correlación ONI–precio de mayor magnitud en los rezagos de 0 a 6 "
        f"fue r={correlaciones[mejor_oni]['oni'][0]:.2f} a {mejor_oni} meses "
        f"(n={correlaciones[mejor_oni]['oni'][1]} pares). Para precipitación, "
        f"el mayor valor absoluto fue r="
        f"{correlaciones[mejor_lluvia]['precipitacion'][0]:.2f} a "
        f"{mejor_lluvia} meses (n={correlaciones[mejor_lluvia]['precipitacion'][1]}). "
        "La lluvia IDEAM solo tiene cobertura local desde 2025; por eso su muestra "
        "es menor.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    _parrafo(
        pdf,
        "<b>Interpretación.</b> Son asociaciones descriptivas entre promedios "
        "mensuales, sensibles a la ventana y a la cobertura. No demuestran que "
        "ENSO o la lluvia causen el precio; deben usarse como señales para "
        "planeación, no como pronóstico aislado.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    pdf.showPage()

    y = _nueva_pagina(pdf, 6, "Pregunta de negocio 3", "Mezcla de generación")
    y = _parrafo(
        pdf,
        "<b>Pregunta.</b> ¿Qué proporción de generación reportada corresponde a "
        "fuentes hidráulica, térmica, solar y eólica, y cómo cambia por fase ENSO?",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    fases = ["El Niño", "La Niña", "Neutral"]
    fuentes = ["Hidráulica", "Térmica", "Solar", "Eólica", "Otras"]
    totales_fase = mezcla.groupby("fase_enso")["generacion"].sum()
    series = []
    for fuente in fuentes:
        valores = []
        for fase in fases:
            fila = mezcla.loc[
                mezcla["fase_enso"].eq(fase) & mezcla["fuente"].eq(fuente),
                "generacion",
            ]
            energia = float(fila.iloc[0]) if not fila.empty else 0
            total = float(totales_fase.get(fase, 0))
            valores.append(100 * energia / total if total else 0)
        series.append((fuente, valores))
    porcentajes = dict(series)
    n_meses = {
        str(fila["fase_enso"]): int(fila["meses"])
        for _, fila in hidro_enso.iterrows()
    }
    _grafica_barras(
        pdf, MARGEN, y - 290, ANCHO - 2 * MARGEN, 258, fases, series, 100, "%",
    )
    y -= 310
    y = _parrafo(
        pdf,
        f"En la generación clasificada durante {cobertura[0]}–{cobertura[1]}, la "
        f"participación hidráulica fue {_fmt(porcentajes['Hidráulica'][0], 1)} % "
        f"en meses El Niño, {_fmt(porcentajes['Hidráulica'][1], 1)} % en La Niña "
        f"y {_fmt(porcentajes['Hidráulica'][2], 1)} % en Neutral. La térmica "
        f"representó {_fmt(porcentajes['Térmica'][0], 1)} %, "
        f"{_fmt(porcentajes['Térmica'][1], 1)} % y "
        f"{_fmt(porcentajes['Térmica'][2], 1)} %, respectivamente. "
        "El catálogo XM clasifica la tecnología; "
        "los tipos no identificados se conservan como “Otras”.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    _parrafo(
        pdf,
        "<b>Implicación.</b> En fases secas, seguir conjuntamente disponibilidad "
        "hídrica, generación hidráulica y despacho térmico. Los grupos tienen "
        f"distintos números de meses ({n_meses.get('El Niño', 0)} El Niño, "
        f"{n_meses.get('La Niña', 0)} La Niña y "
        f"{n_meses.get('Neutral', 0)} Neutral); no son "
        "estimaciones causales ni comparaciones con igual tamaño de muestra.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    pdf.showPage()

    y = _nueva_pagina(pdf, 7, "Pregunta de negocio 4", "Patrones de demanda")
    y = _parrafo(
        pdf,
        "<b>Pregunta.</b> ¿Cómo cambia la demanda por hora y día de semana, y "
        "cuál es la hora pico promedio?",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    demanda_etiquetas = [f"{int(hora):02d}:00" for hora in demanda["hora"]]
    _grafica_lineas(
        pdf, MARGEN, y - 285, ANCHO - 2 * MARGEN, 250, demanda_etiquetas,
        [("Demanda promedio reportada", demanda["demanda"].astype(float).tolist())],
        7_000_000, 12_000_000,
    )
    pico = demanda.loc[demanda["demanda"].idxmax()]
    minimo_demanda = demanda.loc[demanda["demanda"].idxmin()]
    y -= 306
    y = _parrafo(
        pdf,
        f"La hora pico promedio fue {int(pico['hora']):02d}:00, con "
        f"{_fmt(float(pico['demanda']) / 1e6, 2)} millones de unidades reportadas; "
        f"el mínimo ocurrió a las {int(minimo_demanda['hora']):02d}:00, con "
        f"{_fmt(float(minimo_demanda['demanda']) / 1e6, 2)} millones. La curva "
        "horaria permite orientar seguimiento operativo, pero la unidad de demanda "
        "se presenta tal como la entrega la fuente XM.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    _parrafo(
        pdf,
        "<b>Implicación.</b> Usar el patrón horario para programar reportes y "
        "revisar exposición en las horas de mayor demanda. No extrapolar el "
        "promedio histórico como pronóstico sin un modelo y validación temporal.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    pdf.showPage()

    y = _nueva_pagina(pdf, 8, "Pregunta de negocio 5", "Ventas y exposición comercial")
    y = _parrafo(
        pdf,
        "<b>Pregunta.</b> ¿Qué volumen se reporta por modalidad de compra y qué "
        "municipios concentran mayor energía vendida en bolsa?",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    energia_total = float(ventas_tipo["energia"].sum())
    tipos_etiquetas = ventas_tipo["tipo_compra"].tolist()
    tipos_pct = [
        100 * float(valor) / energia_total if energia_total else 0
        for valor in ventas_tipo["energia"]
    ]
    ventas_municipio = ventas_municipio.sort_values("energia_bolsa", ascending=False)
    municipal_etiquetas = [str(x) for x in ventas_municipio["municipio"]]
    municipal_gwh = (ventas_municipio["energia_bolsa"] / 1e6).astype(float).tolist()
    ancho_grafica = (ANCHO - 2 * MARGEN - 18) / 2
    _grafica_barras(
        pdf, MARGEN, y - 292, ancho_grafica, 252, tipos_etiquetas,
        [("Participación de energía (%)", tipos_pct)], 100, "%",
    )
    _grafica_barras(
        pdf, MARGEN + ancho_grafica + 18, y - 292, ancho_grafica, 252,
        municipal_etiquetas, [("Energía Bolsa (GWh)", municipal_gwh)],
        max(municipal_gwh) * 1.1 if municipal_gwh else 1, "",
    )
    y -= 314
    bolsa_fila = ventas_tipo.loc[ventas_tipo["tipo_compra"].eq("Bolsa")]
    bolsa_share = 100 * float(bolsa_fila["energia"].sum()) / energia_total
    medellin = ventas_municipio.iloc[0]
    y = _parrafo(
        pdf,
        f"Del total de energía vendida, {_fmt(bolsa_share, 1)} % se reportó como "
        f"Bolsa y {_fmt(100 - bolsa_share, 1)} % como Contrato. Medellín tuvo el "
        f"mayor volumen absoluto de energía en Bolsa "
        f"({_fmt(float(medellin['energia_bolsa']) / 1e6, 1)} GWh); su proporción "
        f"dentro del municipio fue "
        f"{_fmt(100 * float(medellin['energia_bolsa']) / float(medellin['energia_total']), 1)} %.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    _parrafo(
        pdf,
        "<b>Recomendación prudente.</b> Mantener seguimiento de exposición por "
        "modalidad y municipio. Estos datos son ventas y valores facturados: no "
        "incluyen costos de compra ni precios contractuales. Por tanto, no permiten "
        "recomendar una proporción óptima de contratos o calcular ahorro real.",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    pdf.showPage()

    y = _nueva_pagina(pdf, 9, "Pregunta propia del equipo", "Embalses y generación hidráulica")
    y = _parrafo(
        pdf,
        "<b>Pregunta.</b> ¿Cómo se relacionan el volumen útil y la generación "
        "hidráulica con la fase ENSO en los meses con datos disponibles?",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    hidro_enso = hidro_enso.set_index("fase_enso").reindex(fases).dropna(how="all").reset_index()
    ancho_grafica = (ANCHO - 2 * MARGEN - 18) / 2
    etiquetas_enso = hidro_enso["fase_enso"].astype(str).tolist()
    _grafica_barras(
        pdf, MARGEN, y - 292, ancho_grafica, 252, etiquetas_enso,
        [("Volumen útil (%)", hidro_enso["volumen_pct"].astype(float).tolist())],
        100, "%",
    )
    generacion_gwh = (
        hidro_enso["generacion_mensual"].astype(float) / 1e6
    ).tolist()
    _grafica_barras(
        pdf, MARGEN + ancho_grafica + 18, y - 292, ancho_grafica, 252,
        etiquetas_enso, [("Generación hidráulica (GWh)", generacion_gwh)],
        max(generacion_gwh) * 1.1 if generacion_gwh else 1, "",
    )
    y -= 314
    y = _parrafo(
        pdf,
        "Los promedios mensuales por fase fueron:",
        MARGEN, y, ANCHO - 2 * MARGEN,
    )
    filas_fase = [["Fase ENSO", "Volumen útil promedio", "Generación hidráulica/mes", "Meses"]]
    for _, fila in hidro_enso.iterrows():
        filas_fase.append([
            str(fila["fase_enso"]),
            f"{_fmt(float(fila['volumen_pct']), 1)} %",
            f"{_fmt(float(fila['generacion_mensual']) / 1e6, 0)} GWh",
            str(int(fila["meses"])),
        ])
    _tabla(pdf, filas_fase, MARGEN, y, [100, 130, 170, 60])
    pdf.showPage()

    y = _nueva_pagina(pdf, 10, "Recomendaciones y límites", "Acciones para la gerencia")
    recomendaciones = [
        ("1. Fortalecer la cobertura hídrica",
         "Incorporar el volumen útil mensual como señal de alerta y evaluar escenarios "
         "de generación hidráulica/térmica. Extender la serie de embalses antes de "
         "comparar con eventos ENSO anteriores a 2024."),
        ("2. Definir estrategia de compra con costos reales",
         f"Usar como línea base la mezcla observada ({_fmt(bolsa_share, 1)} % Bolsa; "
         f"{_fmt(100 - bolsa_share, 1)} % Contrato) para monitoreo. Antes de cambiar "
         "la proporción, integrar costos de compra, precios contractuales, penalidades "
         "y demanda esperada; las ventas no representan esos costos."),
        ("3. Priorizar análisis por exposición absoluta",
         "Medellín concentra el mayor volumen vendido en Bolsa, pero su porcentaje "
         "de modalidad es cercano al promedio. Revisar conjuntamente volumen y "
         "porcentaje para evitar confundir tamaño del municipio con riesgo relativo."),
        ("4. Tratar ENSO y clima como señales, no como causalidad",
         "Las correlaciones mensuales son moderadas y la lluvia local cubre una "
         "ventana corta. Validar relaciones fuera de muestra e incorporar estaciones "
         "representativas de cuencas antes de usar estos indicadores para pronóstico."),
        ("5. Operacionalizar alertas y trazabilidad",
         "Programar seguimiento de hora pico, calidad, cuarentenas y cambios de "
         "cobertura. Conservar los datos originales y registrar toda actualización "
         "del snapshot oro utilizado por el dashboard."),
    ]
    for titulo, detalle in recomendaciones:
        pdf.setFillColor(AZUL)
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(MARGEN, y, titulo)
        y -= 8
        y = _parrafo(pdf, detalle, MARGEN + 10, y, ANCHO - 2 * MARGEN - 10, 9, 12)
    y -= 2
    pdf.setFillColor(AZUL)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(MARGEN, y, "Limitaciones")
    y -= 16
    limites = (
        "La serie local de embalses inicia en 2024; IDEAM tiene datos desde 2025 y "
        "no delimita cuencas. NASA POWER representa una grilla para un punto de "
        "referencia, no una estación local. La generación conserva la unidad "
        "reportada por XM. El ONI es una serie trimestral móvil asignada al mes "
        "central. Las ventas no incluyen costos de adquisición ni precios de "
        "contratos. Los resultados son descriptivos, no estimaciones causales ni "
        "pronósticos."
    )
    _parrafo(pdf, limites, MARGEN, y, ANCHO - 2 * MARGEN, 9, 12)
    pdf.showPage()
    pdf.save()
    return destino


def main() -> None:
    archivo = generar_informe()
    print(f"Informe generado: {archivo}")


if __name__ == "__main__":
    main()
