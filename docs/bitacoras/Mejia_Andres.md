# Bitácora individual — Observatorio Energía y Clima

## Identificación

| Campo | Detalle |
|---|---|
| Estudiante | Andrés Mejía Peláez |
| Usuario de GitHub | `amdrez22IUD` |
| Rol en el equipo | Analytics Engineer |
| Evidencia | EA2: Calidad de datos y modelo dimensional; EA3: Entrega final |

## Actividades y aportes

| Fecha | Actividad | Resultado |
|---|---|---|
| 2026-10-31 | Amplié la limpieza de EnerAndes a las hojas 2023–2026. Incorporé la normalización de fechas y unidades, reglas para municipios y categorías, métricas de calidad y cuarentena. | La transformación conserva 4.007 filas válidas y 43 filas en cuarentena de 4.184 filas recibidas. Pull request #16. |
| 2026-10-31 | Implementé las transformaciones y validaciones de las fuentes XM, IDEAM, NOAA ONI y NASA POWER; agregué pruebas para las reglas de limpieza. | Las tablas plata se validan con Pandera; XM horario queda en formato largo y ONI se asigna a su mes central con fase ENSO. Pull request #17. |
| 2026-10-31 | Amplié el modelo dbt/DuckDB con dimensiones y hechos para ventas, mercado horario y generación por recurso. | El modelo dimensional conserva las relaciones con el catálogo de recursos y sus pruebas dbt. Pull request #18. |
| 2026-10-31 | Implementé la orquestación de plata y oro, el reporte consolidado de calidad, las consultas de negocio y la documentación del modelo. | `python -m src.transformar` ejecuta las transformaciones y `dbt build`; se documentaron las consultas y el diccionario de datos. Pull request #19. |

## Evidencia de colaboración

| Commit | Aporte | Pull request |
|---|---|---|
| `551e27b` | Limpieza multianual de EnerAndes, reporte y pruebas. | [#16](https://github.com/Amdrez22IUD/observatorio-energia/pull/16) |
| `313aecc` | Limpieza y pruebas de las demás fuentes. | [#17](https://github.com/Amdrez22IUD/observatorio-energia/pull/17) |
| `e197b75` | Hechos, dimensiones y pruebas del esquema estrella. | [#18](https://github.com/Amdrez22IUD/observatorio-energia/pull/18) |
| `3aff959` | Orquestación, reporte, diccionario, consultas y documentación. | [#19](https://github.com/Amdrez22IUD/observatorio-energia/pull/19) |

## Validación

- `python -m pytest -q`: 39 pruebas aprobadas.
- `python -m src.transformar`: ejecución completa de plata y oro; `dbt build` finalizó con 48 pruebas aprobadas y sin errores.
- `python -m src.consultar`: ejecución correcta de las consultas SQL de bronce y oro.
- `git diff --check`: sin errores de formato.

## Reflexión

El trabajo conectó las reglas de calidad con el modelo analítico: conservar las filas no corregibles en cuarentena permitió medir los problemas sin perder evidencia, y las pruebas de Pandera y dbt ayudaron a validar tanto las tablas limpias como las relaciones del esquema estrella. La orquestación dejó un flujo reproducible para construir las capas plata y oro desde los datos bronce disponibles.

## Pendientes individuales de entrega

- Video individual de sustentación EA2: [ver video](https://drive.google.com/file/d/1m8cGoIUgWz3OU7RlUB35Z9nHFCqZxwLN/view?usp=drive_link).

## Evidencia 3 — entrega final

| Campo | Detalle |
|---|---|
| Rol en semanas 5–7 | BI Analyst |
| Rama de trabajo | `feat/entrega-final` |

### Aportes preparados

| Fecha | Actividad | Resultado |
|---|---|---|
| 2026-11-28 | Preparé la publicación del dashboard en Streamlit Community Cloud con un snapshot versionado de las tablas oro y una ruta de respaldo cuando no está disponible la base DuckDB local. | La app puede cargar los Parquet de `dashboard/data/gold/`; se añadieron pruebas de selección de la fuente. |
| 2026-11-28 | Construí un generador reproducible del informe ejecutivo desde la capa oro y el reporte de calidad. | `docs/informe_final.pdf` contiene 10 páginas, una sección y evidencia gráfica para cada pregunta de negocio. |
| 2026-11-28 | Actualicé la documentación de la entrega final, los hallazgos, las limitaciones, el uso de IA y la rotación de roles. | El README enlaza el informe, documenta la ejecución y deja pendiente solo el enlace público tras desplegar la app. |

### Validación y estado de publicación

- `python -m pytest -q`: 48 pruebas aprobadas.
- `python -m src.generar_informe_final`: PDF generado; se verificaron 10 páginas.
- GitHub Actions: la primera ejecución integral en `main` terminó correctamente; la extracción de bronce tomó aproximadamente 26 minutos.
- La rama sigue en revisión local; no se ha hecho commit ni push de esta entrega.

### Pendientes individuales

- Revisar los aportes y publicar el dashboard en Streamlit Community Cloud después del merge; agregar el enlace público al README.
- Registrar los commits y el PR individuales requeridos, completar el video de sustentación EA3 y publicar la etiqueta `final` al cerrar la entrega.
