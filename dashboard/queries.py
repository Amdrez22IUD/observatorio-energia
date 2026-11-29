"""Consultas agregadas para el dashboard; DuckDB reduce los hechos antes de cargarlos."""
from collections.abc import Sequence
from datetime import date

import pandas as pd


def _filtro_fecha_fase(
    fecha_sql: str,
    fase_sql: str,
    inicio: date,
    fin: date,
    fases: Sequence[str],
) -> tuple[str, list[object]]:
    condiciones = [f"{fecha_sql} between ? and ?"]
    parametros: list[object] = [inicio, fin]
    if fases:
        marcadores = ", ".join("?" for _ in fases)
        condiciones.append(f"{fase_sql} in ({marcadores})")
        parametros.extend(fases)
    return " and ".join(condiciones), parametros


def obtener_opciones(con) -> dict[str, object]:
    limites = con.execute(
        """
        select min(fecha), max(fecha)
        from (
            select cast(periodo || '-01' as date) as fecha
            from dim_mes
            union all
            select f.fecha
            from fact_mercado_horario m
            join dim_fecha f using (fecha_id)
        )
        """
    ).fetchone()
    return {
        "inicio": limites[0],
        "fin": limites[1],
        "municipios": [
            fila[0] for fila in con.execute(
                "select municipio from dim_municipio order by municipio"
            ).fetchall()
        ],
        "municipios_estacion": [
            fila[0] for fila in con.execute(
                "select distinct municipio from dim_estacion "
                "where municipio is not null order by municipio"
            ).fetchall()
        ],
        "segmentos": [
            fila[0] for fila in con.execute(
                "select segmento from dim_segmento order by segmento"
            ).fetchall()
        ],
        "fases": [
            fila[0] for fila in con.execute(
                """
                select distinct d.fase_enso
                from fact_mercado_horario m
                join dim_fecha d using (fecha_id)
                where d.fase_enso is not null
                order by d.fase_enso
                """
            ).fetchall()
        ],
    }


def consultar_hidrologia_mensual(
    con,
    inicio: date,
    fin: date,
    fases: Sequence[str],
) -> pd.DataFrame:
    filtro, parametros = _filtro_fecha_fase("d.fecha", "d.fase_enso", inicio, fin, fases)
    return con.execute(
        f"""
        select
            date_trunc('month', d.fecha)::date as mes,
            avg(h.porcentaje_util) * 100 as volumen_util_pct,
            avg(h.aportes_energia) as aportes_energia_promedio
        from fact_hidrologia_diaria h
        join dim_fecha d using (fecha_id)
        where h.codigo_sistema = 'Sistema'
            and {filtro}
        group by 1
        order by 1
        """,
        parametros,
    ).fetchdf()


def consultar_clima_precio_mensual(
    con,
    inicio: date,
    fin: date,
    fases: Sequence[str],
    municipio_estacion: str | None,
) -> pd.DataFrame:
    filtro, parametros = _filtro_fecha_fase("d.fecha", "d.fase_enso", inicio, fin, fases)
    filtro_estacion = ""
    parametros_precipitacion: list[object] = []
    if municipio_estacion:
        filtro_estacion = "and e.municipio = ?"
        parametros_precipitacion.append(municipio_estacion)
    return con.execute(
        f"""
        with precipitacion_estacion_mes as (
            select
                date_trunc('month', d.fecha)::date as mes,
                p.codigo_estacion,
                sum(p.precipitacion_mm) as precipitacion_mes_mm
            from fact_precipitacion_diaria p
            join dim_fecha d using (fecha_id)
            join dim_estacion e using (codigo_estacion)
            where {filtro}
                {filtro_estacion}
            group by 1, 2
        ),
        precipitacion_mes as (
            select
                mes,
                avg(precipitacion_mes_mm) as precipitacion_mm
            from precipitacion_estacion_mes
            group by mes
        ),
        mercado_mes as (
            select
                date_trunc('month', d.fecha)::date as mes,
                avg(m.precio_bolsa) as precio_bolsa_promedio,
                avg(d.oni) as oni,
                first(d.fase_enso order by d.fecha) as fase_enso
            from fact_mercado_horario m
            join dim_fecha d using (fecha_id)
            where {filtro}
            group by 1
        )
        select
            mercado.mes,
            mercado.precio_bolsa_promedio,
            mercado.oni,
            mercado.fase_enso,
            precipitacion.precipitacion_mm
        from mercado_mes mercado
        left join precipitacion_mes precipitacion using (mes)
        order by mercado.mes
        """,
        parametros + parametros_precipitacion + parametros,
    ).fetchdf()


def consultar_mezcla_generacion(
    con,
    inicio: date,
    fin: date,
    fases: Sequence[str],
) -> pd.DataFrame:
    filtro, parametros = _filtro_fecha_fase("d.fecha", "d.fase_enso", inicio, fin, fases)
    return con.execute(
        f"""
        select
            date_trunc('month', d.fecha)::date as mes,
            case
                when upper(r.tipo) like '%HIDRAUL%' then 'Hidráulica'
                when upper(r.tipo) like '%TERM%' then 'Térmica'
                when upper(r.tipo) like '%SOLAR%' then 'Solar'
                when upper(r.tipo) like '%EOL%' then 'Eólica'
                else 'Otras'
            end as fuente,
            sum(g.generacion) as generacion_reportada
        from fact_generacion_recurso g
        join dim_fecha d using (fecha_id)
        join dim_recurso r using (codigo_recurso)
        where {filtro}
        group by 1, 2
        order by 1, 2
        """,
        parametros,
    ).fetchdf()


def consultar_perfiles_demanda(
    con,
    inicio: date,
    fin: date,
    fases: Sequence[str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    filtro, parametros = _filtro_fecha_fase("d.fecha", "d.fase_enso", inicio, fin, fases)
    por_hora = con.execute(
        f"""
        select h.hora, avg(m.demanda) as demanda_promedio
        from fact_mercado_horario m
        join dim_fecha d using (fecha_id)
        join dim_hora h using (hora_id)
        where {filtro}
        group by h.hora
        order by h.hora
        """,
        parametros,
    ).fetchdf()
    por_dia = con.execute(
        f"""
        select d.dia_semana_num, d.dia_semana, avg(m.demanda) as demanda_promedio
        from fact_mercado_horario m
        join dim_fecha d using (fecha_id)
        where {filtro}
        group by d.dia_semana_num, d.dia_semana
        order by d.dia_semana_num
        """,
        parametros,
    ).fetchdf()
    por_mes = con.execute(
        f"""
        select d.mes, avg(m.demanda) as demanda_promedio
        from fact_mercado_horario m
        join dim_fecha d using (fecha_id)
        where {filtro}
        group by d.mes
        order by d.mes
        """,
        parametros,
    ).fetchdf()
    return por_hora, por_dia, por_mes


def consultar_ventas_mensuales(
    con,
    inicio: date,
    fin: date,
    fases: Sequence[str],
    municipios: Sequence[str],
    segmentos: Sequence[str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    filtro, parametros = _filtro_fecha_fase(
        "cast(m.periodo || '-01' as date)", "d.fase_enso", inicio, fin, fases
    )
    condiciones = [filtro]
    parametros_totales = list(parametros)
    if municipios:
        marcadores = ", ".join("?" for _ in municipios)
        condiciones.append(f"mun.municipio in ({marcadores})")
        parametros_totales.extend(municipios)
    if segmentos:
        marcadores = ", ".join("?" for _ in segmentos)
        condiciones.append(f"s.segmento in ({marcadores})")
        parametros_totales.extend(segmentos)
    where_sql = " and ".join(condiciones)
    base = f"""
        from fact_ventas_mensual v
        join dim_mes m using (mes_id)
        join dim_fecha d using (fecha_id)
        join dim_municipio mun on v.municipio_id = mun.municipio_id
        join dim_segmento s using (segmento_id)
        where {where_sql}
    """
    por_tipo = con.execute(
        f"""
        select cast(m.periodo || '-01' as date) as mes, v.tipo_compra,
            sum(v.energia_kwh) as energia_kwh, sum(v.valor_cop) as valor_cop
        {base}
        group by 1, 2
        order by 1, 2
        """,
        parametros_totales,
    ).fetchdf()
    por_municipio = con.execute(
        f"""
        select mun.municipio, sum(v.energia_kwh) as energia_kwh,
            sum(v.valor_cop) as valor_cop,
            sum(case when v.tipo_compra = 'Bolsa' then v.energia_kwh else 0 end)
                as energia_bolsa_kwh
        {base}
        group by mun.municipio
        order by energia_bolsa_kwh desc
        """,
        parametros_totales,
    ).fetchdf()
    por_segmento = con.execute(
        f"""
        select s.segmento, sum(v.energia_kwh) as energia_kwh,
            sum(v.valor_cop) as valor_cop,
            sum(case when v.tipo_compra = 'Bolsa' then v.energia_kwh else 0 end)
                as energia_bolsa_kwh
        {base}
        group by s.segmento
        order by energia_bolsa_kwh desc
        """,
        parametros_totales,
    ).fetchdf()
    return por_tipo, por_municipio, por_segmento


def consultar_precio_bolsa_mensual(
    con,
    inicio: date,
    fin: date,
    fases: Sequence[str],
) -> pd.DataFrame:
    filtro, parametros = _filtro_fecha_fase("d.fecha", "d.fase_enso", inicio, fin, fases)
    return con.execute(
        f"""
        select date_trunc('month', d.fecha)::date as mes,
            avg(m.precio_bolsa) as precio_bolsa_promedio
        from fact_mercado_horario m
        join dim_fecha d using (fecha_id)
        where {filtro}
        group by 1
        order by 1
        """,
        parametros,
    ).fetchdf()


def consultar_hidro_generacion_enso(
    con,
    inicio: date,
    fin: date,
    fases: Sequence[str],
) -> pd.DataFrame:
    filtro, parametros = _filtro_fecha_fase("d.fecha", "d.fase_enso", inicio, fin, fases)
    return con.execute(
        f"""
        with volumen as (
            select date_trunc('month', d.fecha)::date as mes,
                avg(h.porcentaje_util) * 100 as volumen_util_pct
            from fact_hidrologia_diaria h
            join dim_fecha d using (fecha_id)
            where h.codigo_sistema = 'Sistema' and {filtro}
            group by 1
        ),
        generacion as (
            select date_trunc('month', d.fecha)::date as mes,
                sum(g.generacion) as generacion_hidraulica_reportada
            from fact_generacion_recurso g
            join dim_fecha d using (fecha_id)
            join dim_recurso r using (codigo_recurso)
            where upper(r.tipo) like '%HIDRAUL%' and {filtro}
            group by 1
        ),
        calendario as (
            select date_trunc('month', fecha)::date as mes,
                first(fase_enso order by fecha) as fase_enso,
                avg(oni) as oni
            from dim_fecha
            where fecha between ? and ?
            group by 1
        )
        select
            c.mes,
            c.fase_enso,
            c.oni,
            v.volumen_util_pct,
            g.generacion_hidraulica_reportada
        from calendario c
        left join volumen v using (mes)
        left join generacion g using (mes)
        order by c.mes
        """,
        parametros + parametros + [inicio, fin],
    ).fetchdf()
