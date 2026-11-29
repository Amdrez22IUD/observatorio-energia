"""Exporta los modelos físicos de oro a archivos Parquet."""
from pathlib import Path

import duckdb

from src import config
from src.utils import log

BASE_DATOS_ORO = config.RAIZ / "data" / "observatorio.duckdb"
DIRECTORIO_ORO = config.RAIZ / "data" / "gold"


def exportar_tablas_oro(
    conexion: duckdb.DuckDBPyConnection,
    destino: Path,
) -> list[Path]:
    tablas = conexion.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'main' AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """
    ).fetchall()
    if not tablas:
        raise RuntimeError("No hay tablas físicas de oro para exportar; ejecute dbt build.")

    destino.mkdir(parents=True, exist_ok=True)
    archivos: list[Path] = []
    for (tabla,) in tablas:
        identificador = '"' + tabla.replace('"', '""') + '"'
        archivo = destino / f"{tabla}.parquet"
        conexion.execute(
            f"COPY (SELECT * FROM {identificador}) "
            "TO ? (FORMAT PARQUET, OVERWRITE_OR_IGNORE TRUE)",
            [str(archivo)],
        )
        archivos.append(archivo)
    return archivos


def main() -> None:
    if not BASE_DATOS_ORO.is_file():
        raise FileNotFoundError(
            f"No existe la base de datos oro: {BASE_DATOS_ORO}. "
            "Ejecute primero `python -m src.transformar`."
        )

    conexion = duckdb.connect(str(BASE_DATOS_ORO), read_only=True)
    try:
        archivos = exportar_tablas_oro(conexion, DIRECTORIO_ORO)
    finally:
        conexion.close()

    log(f"Tablas de oro exportadas: {len(archivos)} en {DIRECTORIO_ORO}")
    for archivo in archivos:
        log(f"   + {archivo.name}")


if __name__ == "__main__":
    main()
