import duckdb
import pytest

from src.exportar_oro import exportar_tablas_oro


def test_exporta_una_tabla_parquet_por_cada_tabla_fisica(tmp_path):
    base_datos = tmp_path / "observatorio.duckdb"
    conexion = duckdb.connect(str(base_datos))
    conexion.execute("CREATE TABLE dim_fecha(fecha_id INTEGER, anio INTEGER)")
    conexion.execute("INSERT INTO dim_fecha VALUES (20260101, 2026)")
    conexion.execute("CREATE TABLE fact_ventas(venta_id INTEGER, energia_kwh DOUBLE)")
    conexion.execute("INSERT INTO fact_ventas VALUES (1, 150.5)")
    conexion.close()

    conexion = duckdb.connect(str(base_datos), read_only=True)
    destino = tmp_path / "tablas" / "oro"
    try:
        archivos = exportar_tablas_oro(conexion, destino)

        assert {archivo.name for archivo in archivos} == {
            "dim_fecha.parquet",
            "fact_ventas.parquet",
        }
        assert conexion.execute(
            "SELECT * FROM read_parquet(?)", [str(destino / "fact_ventas.parquet")]
        ).fetchall() == [(1, 150.5)]
    finally:
        conexion.close()


def test_reexportar_actualiza_archivo_parquet_existente(tmp_path):
    conexion = duckdb.connect(":memory:")
    conexion.execute("CREATE TABLE dim_mes(mes_id INTEGER)")
    conexion.execute("INSERT INTO dim_mes VALUES (1)")
    exportar_tablas_oro(conexion, tmp_path)
    conexion.execute("INSERT INTO dim_mes VALUES (2)")

    exportar_tablas_oro(conexion, tmp_path)

    assert conexion.execute(
        "SELECT * FROM read_parquet(?) ORDER BY mes_id", [str(tmp_path / "dim_mes.parquet")]
    ).fetchall() == [(1,), (2,)]
    conexion.close()


def test_falla_si_no_hay_tablas_fisicas_de_oro(tmp_path):
    conexion = duckdb.connect(":memory:")
    conexion.execute("CREATE VIEW stg_ventas AS SELECT 1 AS venta_id")

    with pytest.raises(RuntimeError, match="dbt build"):
        exportar_tablas_oro(conexion, tmp_path / "oro")

    assert not (tmp_path / "oro").exists()
    conexion.close()
