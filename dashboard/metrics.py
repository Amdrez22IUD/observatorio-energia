"""Cálculos pequeños y verificables usados por las visualizaciones."""
import pandas as pd


def participacion_generacion(datos: pd.DataFrame) -> pd.DataFrame:
    if datos.empty:
        return pd.DataFrame()
    matriz = datos.pivot_table(
        index="mes",
        columns="fuente",
        values="generacion_reportada",
        aggfunc="sum",
        fill_value=0,
    ).sort_index()
    totales = matriz.sum(axis=1).replace(0, pd.NA)
    return matriz.div(totales, axis=0).mul(100).fillna(0)


def correlaciones_rezagadas(datos: pd.DataFrame, rezago_meses: int) -> dict[str, tuple[float | None, int]]:
    ordenados = datos.sort_values("mes").reset_index(drop=True)
    resultado: dict[str, tuple[float | None, int]] = {}
    for columna, etiqueta in (("oni", "oni"), ("precipitacion_mm", "precipitacion")):
        pares = pd.concat(
            [
                ordenados[columna].shift(rezago_meses).rename("clima"),
                ordenados["precio_bolsa_promedio"].rename("precio"),
            ],
            axis=1,
        ).dropna()
        correlacion = None
        if len(pares) >= 2:
            valor = pares["clima"].corr(pares["precio"])
            if pd.notna(valor):
                correlacion = float(valor)
        resultado[etiqueta] = (correlacion, len(pares))
    return resultado


def valor_referencial_contrato_en_bolsa(
    ventas: pd.DataFrame,
    precios: pd.DataFrame,
) -> pd.DataFrame:
    columnas = [
        "mes",
        "energia_contrato_kwh",
        "precio_bolsa_promedio",
        "valor_referencial_bolsa_cop",
    ]
    if ventas.empty or precios.empty:
        return pd.DataFrame(columns=columnas)
    contratos = (
        ventas.loc[ventas["tipo_compra"].eq("Contrato")]
        .groupby("mes", as_index=False)
        .agg(
            energia_contrato_kwh=("energia_kwh", "sum"),
        )
    )
    resultado = contratos.merge(precios, on="mes", how="inner")
    resultado["valor_referencial_bolsa_cop"] = (
        resultado["energia_contrato_kwh"] * resultado["precio_bolsa_promedio"]
    )
    return resultado[columnas].sort_values("mes").reset_index(drop=True)
