"""Conexiones DuckDB para la base oro o sus tablas Parquet exportadas."""
import re
from pathlib import Path

import duckdb


def conectar_oro(ruta: str | Path) -> duckdb.DuckDBPyConnection:
    origen = Path(ruta)
    if origen.is_file():
        return duckdb.connect(str(origen), read_only=True)
    if not origen.is_dir():
        raise FileNotFoundError(f"No existe la base de datos ni el directorio oro: {origen}")

    archivos = sorted(origen.glob("*.parquet"))
    if not archivos:
        raise FileNotFoundError(f"No hay tablas Parquet de oro en: {origen}")

    conexion = duckdb.connect(":memory:")
    for archivo in archivos:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", archivo.stem):
            conexion.close()
            raise ValueError(f"Nombre de tabla oro no válido: {archivo.stem}")
        conexion.read_parquet(str(archivo)).create_view(archivo.stem)
    return conexion
