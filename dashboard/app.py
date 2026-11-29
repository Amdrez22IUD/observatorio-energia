"""Aplicación Streamlit del Observatorio Energía y Clima."""
import os
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from dashboard.conexion import conectar_oro
from dashboard.metrics import (
    correlaciones_rezagadas,
    participacion_generacion,
    valor_referencial_contrato_en_bolsa,
)
from dashboard.queries import (
    consultar_clima_precio_mensual,
    consultar_hidrologia_mensual,
    consultar_hidro_generacion_enso,
    consultar_mezcla_generacion,
    consultar_perfiles_demanda,
    consultar_precio_bolsa_mensual,
    consultar_ventas_mensuales,
    obtener_opciones,
)

def _ruta_base_datos() -> Path:
    configurada = os.getenv("OBSERVATORIO_DB_PATH", "data/observatorio.duckdb")
    ruta = Path(configurada)
    ruta = ruta if ruta.is_absolute() else RAIZ / ruta
    if not ruta.is_file() and "OBSERVATORIO_DB_PATH" not in os.environ:
        directorios_parquet = (
            RAIZ / "data" / "gold",
            RAIZ / "dashboard" / "data" / "gold",
        )
        for directorio in directorios_parquet:
            if any(directorio.glob("*.parquet")):
                return directorio
    return ruta


def _numero(valor: float, decimales: int = 0) -> str:
    return f"{valor:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _energia_teravatios_hora(energia_kwh: float) -> str:
    return f"{_numero(energia_kwh / 1_000_000_000, 2)} TWh"


@st.cache_data(ttl=600, show_spinner="Consultando la capa oro…")
def _cargar_vistas(
    ruta: str,
    inicio: date,
    fin: date,
    fases: tuple[str, ...],
    municipios: tuple[str, ...],
    segmentos: tuple[str, ...],
    municipio_estacion: str | None,
) -> dict[str, object]:
    conexion = conectar_oro(ruta)
    try:
        hidrologia = consultar_hidrologia_mensual(conexion, inicio, fin, fases)
        clima_precio = consultar_clima_precio_mensual(
            conexion, inicio, fin, fases, municipio_estacion
        )
        mezcla = consultar_mezcla_generacion(conexion, inicio, fin, fases)
        demanda_hora, demanda_dia, demanda_mes = consultar_perfiles_demanda(
            conexion, inicio, fin, fases
        )
        ventas_tipo, ventas_municipio, ventas_segmento = consultar_ventas_mensuales(
            conexion, inicio, fin, fases, municipios, segmentos
        )
        precio_mensual = consultar_precio_bolsa_mensual(conexion, inicio, fin, fases)
        hidro_generacion = consultar_hidro_generacion_enso(conexion, inicio, fin, fases)
        return {
            "hidrologia": hidrologia,
            "clima_precio": clima_precio,
            "mezcla": mezcla,
            "demanda_hora": demanda_hora,
            "demanda_dia": demanda_dia,
            "demanda_mes": demanda_mes,
            "ventas_tipo": ventas_tipo,
            "ventas_municipio": ventas_municipio,
            "ventas_segmento": ventas_segmento,
            "precio_mensual": precio_mensual,
            "hidro_generacion": hidro_generacion,
        }
    finally:
        conexion.close()


@st.cache_data(ttl=600, show_spinner=False)
def _cargar_opciones(ruta: str) -> dict[str, object]:
    conexion = conectar_oro(ruta)
    try:
        return obtener_opciones(conexion)
    finally:
        conexion.close()


def _mostrar_dashboard() -> None:
    st.set_page_config(
        page_title="Observatorio Energía y Clima",
        page_icon="⚡",
        layout="wide",
    )
    st.title("Observatorio Energía y Clima")
    st.caption("Dashboard de negocio conectado a la capa oro en DuckDB.")

    ruta = _ruta_base_datos()
    if not ruta.is_file() and not ruta.is_dir():
        st.error(f"No existe la base de datos ni el directorio de tablas oro: `{ruta}`.")
        st.code("python -m src.pipeline\npython -m src.transformar")
        st.stop()
    if ruta.is_dir() and not any(ruta.glob("*.parquet")):
        st.error(f"No hay archivos Parquet de oro en: `{ruta}`.")
        st.stop()

    opciones = _cargar_opciones(str(ruta))
    if opciones["inicio"] is None or opciones["fin"] is None:
        st.error("La capa oro no contiene fechas para construir los filtros.")
        st.stop()

    with st.sidebar:
        st.header("Filtros")
        rango = st.date_input(
            "Periodo",
            value=(opciones["inicio"], opciones["fin"]),
            min_value=opciones["inicio"],
            max_value=opciones["fin"],
            format="YYYY-MM-DD",
        )
        fases = st.multiselect("Fase ENSO", opciones["fases"], default=opciones["fases"])
        municipios = st.multiselect("Municipio de ventas", opciones["municipios"])
        segmentos = st.multiselect("Segmento", opciones["segmentos"])
        estaciones = ["Todos"] + opciones["municipios_estacion"]
        municipio_estacion = st.selectbox("Municipio de estación IDEAM", estaciones)

    if isinstance(rango, tuple):
        if len(rango) != 2:
            st.info("Selecciona una fecha inicial y una fecha final.")
            st.stop()
        inicio, fin = rango
    else:
        inicio = fin = rango
    if inicio > fin:
        st.error("La fecha inicial debe ser anterior o igual a la fecha final.")
        st.stop()

    datos = _cargar_vistas(
        str(ruta),
        inicio,
        fin,
        tuple(fases),
        tuple(municipios),
        tuple(segmentos),
        None if municipio_estacion == "Todos" else municipio_estacion,
    )

    precio = datos["clima_precio"]
    hidro = datos["hidrologia"]
    ventas_tipo = datos["ventas_tipo"]
    mezcla = participacion_generacion(datos["mezcla"])
    energia_total = float(ventas_tipo["energia_kwh"].sum()) if not ventas_tipo.empty else 0
    precio_promedio = (
        float(precio["precio_bolsa_promedio"].mean())
        if not precio.empty else float("nan")
    )
    volumen_actual = (
        float(hidro.iloc[-1]["volumen_util_pct"]) if not hidro.empty else float("nan")
    )
    bolsa = (
        float(ventas_tipo.loc[ventas_tipo["tipo_compra"].eq("Bolsa"), "energia_kwh"].sum())
        if not ventas_tipo.empty else 0
    )
    participacion_bolsa = 100 * bolsa / energia_total if energia_total else float("nan")

    indicadores = st.columns(4)
    indicadores[0].metric("Energía vendida", _energia_teravatios_hora(energia_total))
    indicadores[1].metric(
        "Precio spot (COP/kWh)",
        _numero(precio_promedio) if pd.notna(precio_promedio) else "Sin datos",
    )
    indicadores[2].metric(
        "Volumen útil (último mes)",
        f"{_numero(volumen_actual, 1)} %" if pd.notna(volumen_actual) else "Sin datos",
    )
    indicadores[3].metric(
        "Energía en bolsa",
        f"{_numero(participacion_bolsa, 1)} %" if pd.notna(participacion_bolsa) else "Sin datos",
    )

    pestanas = st.tabs([
        "1. Riesgo hídrico",
        "2. Clima y precio",
        "3. Mezcla de generación",
        "4. Demanda",
        "5. Impacto comercial",
        "6. Pregunta del equipo",
    ])

    with pestanas[0]:
        st.subheader(
            "¿Cómo ha evolucionado el volumen útil y cómo se compara con El Niño "
            "2015–2016 y 2023–2024?"
        )
        if hidro.empty:
            st.info("No hay datos hidrológicos en el periodo y filtros seleccionados.")
        else:
            serie = hidro.set_index("mes")[["volumen_util_pct"]]
            st.line_chart(serie, y_label="Volumen útil promedio (%)")
            st.dataframe(hidro, hide_index=True, use_container_width=True)
        st.warning(
            "La serie local de XM disponible comienza en enero de 2024. "
            "No permite comparar numéricamente con El Niño 2015–2016 ni con todo 2023."
        )

    with pestanas[1]:
        st.subheader(
            "¿Qué relación hay entre ONI, lluvia en las cuencas y precio de bolsa? "
            "¿Con cuántos meses de rezago se nota el efecto?"
        )
        rezago = st.slider("Meses de rezago del clima frente al precio", 0, 6, 0)
        if precio.empty:
            st.info("No hay datos de mercado en el periodo seleccionado.")
        else:
            st.markdown("**Precio de bolsa mensual (COP/kWh)**")
            st.line_chart(precio.set_index("mes")[["precio_bolsa_promedio"]])
            oni = precio.dropna(subset=["oni"])
            st.markdown("**ONI mensual**")
            if oni.empty:
                st.info("No hay valores ONI para el periodo seleccionado.")
            else:
                st.line_chart(oni.set_index("mes")[["oni"]])
            lluvia = precio.dropna(subset=["precipitacion_mm"])
            st.markdown("**Precipitación mensual promedio por estación (mm)**")
            if lluvia.empty:
                st.info("No hay observaciones IDEAM coincidentes con este periodo/municipio.")
            else:
                st.line_chart(lluvia.set_index("mes")[["precipitacion_mm"]])
            correlaciones = correlaciones_rezagadas(precio, rezago)
            indicadores_clima = st.columns(2)
            for columna, etiqueta in enumerate(("oni", "precipitacion")):
                valor, n_pares = correlaciones[etiqueta]
                indicadores_clima[columna].metric(
                    f"Correlación {etiqueta}–precio (n={n_pares})",
                    f"{valor:.2f}" if valor is not None else "No calculable",
                )
            st.caption(
                "La correlación es descriptiva, no demuestra causalidad. "
                "El rezago compara el dato climático de meses previos con el precio del mes actual."
            )
        st.info(
            "IDEAM tiene cobertura local desde enero de 2025 y no incluye delimitación de cuencas; "
            "la lluvia se resume como promedio de totales mensuales por estación."
        )

    with pestanas[2]:
        st.subheader(
            "¿Qué proporción de la energía viene de fuente hidráulica, térmica, solar y "
            "eólica, y cómo cambia esa mezcla en épocas secas?"
        )
        if mezcla.empty:
            st.info("No hay generación en el periodo y filtros seleccionados.")
        else:
            st.area_chart(mezcla, y_label="Participación mensual (%)")
            st.caption(
                "Las categorías tecnológicas se agrupan a partir del tipo del catálogo XM; "
                "los tipos no identificados se muestran como Otras."
            )

    with pestanas[3]:
        st.subheader(
            "¿Cuáles son los patrones de demanda por hora, día de la semana y mes? "
            "¿Cuál es la hora pico?"
        )
        demanda_hora = datos["demanda_hora"]
        demanda_dia = datos["demanda_dia"]
        demanda_mes = datos["demanda_mes"]
        if demanda_hora.empty:
            st.info("No hay demanda en el periodo y filtros seleccionados.")
        else:
            pico = demanda_hora.loc[demanda_hora["demanda_promedio"].idxmax()]
            col_pico, col_magnitud = st.columns(2)
            col_pico.metric("Hora pico promedio", f"{int(pico['hora']):02d}:00")
            col_magnitud.metric(
                "Demanda promedio en hora pico",
                f"{_numero(float(pico['demanda_promedio']))}",
            )
            col_hora, col_dia = st.columns(2)
            col_hora.line_chart(
                demanda_hora.set_index("hora")[["demanda_promedio"]],
                y_label="Demanda promedio",
            )
            col_dia.bar_chart(
                demanda_dia.set_index("dia_semana")[["demanda_promedio"]],
                y_label="Demanda promedio",
            )
            st.bar_chart(
                demanda_mes.set_index("mes")[["demanda_promedio"]],
                y_label="Demanda promedio por mes",
            )

    with pestanas[4]:
        st.subheader(
            "¿Cuánto habría costado comprar en bolsa en lugar de por contrato cada mes? "
            "¿Qué municipios o segmentos concentran el riesgo?"
        )
        if ventas_tipo.empty:
            st.info("No hay ventas en el periodo y filtros seleccionados.")
        else:
            mensual = ventas_tipo.pivot_table(
                index="mes", columns="tipo_compra", values="energia_kwh", aggfunc="sum"
            ).fillna(0)
            st.markdown("**Energía vendida por modalidad**")
            st.area_chart(mensual, y_label="Energía (kWh)")
            referencia = valor_referencial_contrato_en_bolsa(
                ventas_tipo, datos["precio_mensual"]
            )
            st.markdown("**Valor nocional del volumen contratado si se valorara al precio spot**")
            if referencia.empty:
                st.info("No hay meses con ventas de contrato y precio spot coincidentes.")
            else:
                st.line_chart(
                    referencia.set_index("mes")[["valor_referencial_bolsa_cop"]],
                    y_label="Valor nocional a precio spot (COP)",
                )
                st.dataframe(referencia, hide_index=True)
            st.warning(
                "La fuente no contiene costos de adquisición ni precios de compra contractuales. "
                "El valor nocional multiplica la energía vendida bajo contrato por el precio spot "
                "mensual; no representa el costo real ni permite calcular ahorros."
            )
            col_municipio, col_segmento = st.columns(2)
            for panel, datos_riesgo, columna in (
                (col_municipio, datos["ventas_municipio"], "municipio"),
                (col_segmento, datos["ventas_segmento"], "segmento"),
            ):
                if datos_riesgo.empty:
                    panel.info("Sin datos para el filtro seleccionado.")
                    continue
                ranking = datos_riesgo.copy()
                ranking["exposicion_bolsa_pct"] = (
                    100 * ranking["energia_bolsa_kwh"] / ranking["energia_kwh"]
                )
                panel.markdown(f"**Exposición a bolsa por {columna} (%)**")
                panel.bar_chart(
                    ranking.set_index(columna)[["exposicion_bolsa_pct"]].head(10),
                    y_label="Energía de ventas en bolsa (%)",
                )

    with pestanas[5]:
        st.subheader(
            "Pregunta del equipo: ¿Cómo se relacionan el volumen útil de los embalses y la "
            "generación hidráulica con la fase ENSO?"
        )
        pregunta = datos["hidro_generacion"].dropna(
            subset=["volumen_util_pct", "generacion_hidraulica_reportada"]
        )
        if pregunta.empty:
            st.info("No hay meses completos de hidrología y generación en los filtros elegidos.")
        else:
            izquierda, derecha = st.columns(2)
            izquierda.markdown("**Volumen útil mensual por fase ENSO (%)**")
            izquierda.bar_chart(
                pregunta.groupby("fase_enso")["volumen_util_pct"].mean().sort_index()
            )
            derecha.markdown("**Generación hidráulica mensual promedio reportada por fase ENSO**")
            derecha.bar_chart(
                pregunta.groupby("fase_enso")["generacion_hidraulica_reportada"]
                .mean()
                .sort_index()
            )
            serie_volumen, serie_generacion = st.columns(2)
            serie_volumen.markdown("**Serie mensual de volumen útil (%)**")
            serie_volumen.line_chart(
                pregunta.set_index("mes")[["volumen_util_pct"]]
            )
            serie_generacion.markdown("**Serie mensual de generación hidráulica**")
            serie_generacion.line_chart(
                pregunta.set_index("mes")[["generacion_hidraulica_reportada"]]
            )
            st.caption(
                "La generación conserva la unidad reportada por XM. La cobertura hidrológica "
                "disponible inicia en 2024, por lo que la comparación no representa la serie "
                "completa de eventos ENSO anteriores."
            )

    st.divider()
    st.caption(
        "Fuente: modelos de la capa oro DuckDB/dbt. Los filtros de fecha, fase ENSO, municipio "
        "y segmento aplican a las visualizaciones compatibles con cada fuente."
    )


if __name__ == "__main__":
    _mostrar_dashboard()
