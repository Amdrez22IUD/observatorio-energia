import duckdb
import pandas as pd
import pytest

from dashboard.app import _ruta_base_datos
from dashboard.conexion import conectar_oro
from dashboard.metrics import (
    correlaciones_rezagadas,
    participacion_generacion,
    valor_referencial_contrato_en_bolsa,
)


def test_participacion_generacion_calcula_porcentajes_mensuales():
    datos = pd.DataFrame([
        {"mes": "2026-01-01", "fuente": "Hidráulica", "generacion_reportada": 75.0},
        {"mes": "2026-01-01", "fuente": "Solar", "generacion_reportada": 25.0},
    ])

    resultado = participacion_generacion(datos)

    assert resultado.loc["2026-01-01", "Hidráulica"] == pytest.approx(75.0)
    assert resultado.loc["2026-01-01", "Solar"] == pytest.approx(25.0)
    assert resultado.sum(axis=1).iloc[0] == pytest.approx(100.0)


def test_correlacion_rezagada_alinea_clima_previo_con_precio_actual():
    datos = pd.DataFrame({
        "mes": pd.date_range("2026-01-01", periods=4, freq="MS"),
        "oni": [0.0, 0.1, 0.2, 0.3],
        "precipitacion_mm": [10.0, 20.0, 30.0, 40.0],
        "precio_bolsa_promedio": [100.0, 200.0, 300.0, 400.0],
    })

    resultado = correlaciones_rezagadas(datos, rezago_meses=1)

    assert resultado["precipitacion"] == pytest.approx((1.0, 3))


def test_valor_referencial_usa_solo_energia_contratada():
    ventas = pd.DataFrame([
        {
            "mes": pd.Timestamp("2026-01-01"),
            "tipo_compra": "Contrato",
            "energia_kwh": 100.0,
            "valor_cop": 50_000.0,
        },
        {
            "mes": pd.Timestamp("2026-01-01"),
            "tipo_compra": "Bolsa",
            "energia_kwh": 25.0,
            "valor_cop": 10_000.0,
        },
    ])
    precios = pd.DataFrame([{
        "mes": pd.Timestamp("2026-01-01"),
        "precio_bolsa_promedio": 300.0,
    }])

    resultado = valor_referencial_contrato_en_bolsa(ventas, precios)

    assert resultado.loc[0, "energia_contrato_kwh"] == pytest.approx(100.0)
    assert resultado.loc[0, "valor_referencial_bolsa_cop"] == pytest.approx(30_000.0)
    assert "diferencia_referencial_cop" not in resultado.columns


def test_dashboard_puede_consultar_tablas_parquet_exportadas(tmp_path):
    conexion = duckdb.connect(":memory:")
    conexion.execute("CREATE TABLE dim_fecha(fecha_id INTEGER, anio INTEGER)")
    conexion.execute("INSERT INTO dim_fecha VALUES (20260101, 2026)")
    conexion.execute(
        "COPY dim_fecha TO ? (FORMAT PARQUET)", [str(tmp_path / "dim_fecha.parquet")]
    )
    conexion.close()

    conexion = conectar_oro(tmp_path)
    try:
        assert conexion.execute("SELECT anio FROM dim_fecha").fetchall() == [(2026,)]
    finally:
        conexion.close()


def test_dashboard_usa_parquet_exportados_si_no_hay_base_duckdb(monkeypatch, tmp_path):
    directorio_oro = tmp_path / "data" / "gold"
    directorio_oro.mkdir(parents=True)
    (directorio_oro / "dim_fecha.parquet").touch()
    monkeypatch.setattr("dashboard.app.RAIZ", tmp_path)
    monkeypatch.delenv("OBSERVATORIO_DB_PATH", raising=False)

    assert _ruta_base_datos() == directorio_oro


def test_dashboard_usa_snapshot_del_repositorio_si_no_hay_artifact_local(
    monkeypatch, tmp_path
):
    directorio_oro = tmp_path / "dashboard" / "data" / "gold"
    directorio_oro.mkdir(parents=True)
    (directorio_oro / "dim_fecha.parquet").touch()
    monkeypatch.setattr("dashboard.app.RAIZ", tmp_path)
    monkeypatch.delenv("OBSERVATORIO_DB_PATH", raising=False)

    assert _ruta_base_datos() == directorio_oro
