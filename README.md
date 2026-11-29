# Observatorio de Energía y Clima

> Proyecto Integrado IV – Integración de Información · IU Digital de Antioquia · 2026-2

El Observatorio integra información pública del mercado eléctrico colombiano y del clima con datos de ventas de EnerAndes. La entrega final automatiza el pipeline bronce–plata–oro, publica un dashboard de negocio y presenta hallazgos y recomendaciones para la gerencia.

## Integrantes

| Nombre | Usuario GitHub | Rol semanas 1–4 | Rol semanas 5–7 |
| --- | --- | --- | --- |
| Andrés Cuenta Personal | `amdrez22` | Data Engineer | Data Quality Analyst |
| Andrés Mejía Peláez | `amdrez22IUD` | Analytics Engineer | BI Analyst |

## Objetivo de la entrega final

Ejecutar de forma automatizada y verificable la extracción, limpieza y modelado dimensional de datos de energía y clima; responder las preguntas de negocio con seis visualizaciones del dashboard; y comunicar los hallazgos, límites y recomendaciones accionables en un informe para EnerAndes.

## Fuentes de datos

| Fuente | Acceso y contenido | Alcance configurado | Salida en bronce |
| --- | --- | --- | --- |
| [XM / Sinergox](https://github.com/EquipoAnaliticaXM/API_XM) | API REST JSON: precio de bolsa, demanda, embalses, generación por recurso, aportes de energía y listado de recursos | Desde 2024-01-01 hasta `FECHA_FIN`; granularidad horaria o diaria. `ListadoRecursos` se consulta en `/lists`. | `xm_precio_bolsa`, `xm_demanda`, `xm_embalses`, `xm_generacion_recurso`, `xm_aportes_energia`, `xm_listado_recursos` |
| [IDEAM – precipitación](https://www.datos.gov.co/resource/s54a-sgyg.json) | API Socrata; precipitación agregada por día y estación | Antioquia desde 2025-01-01; consultas por ventanas semanales | `ideam_precipitacion_diaria` |
| [IDEAM – temperatura](https://datos.gov.co/d/sbwg-7ju4) | Dataset `sbwg-7ju4`; observaciones de sensores de temperatura del aire a 2 m, resumidas en promedio, mínimo y máximo diarios por estación | Antioquia desde 2025-01-01; consultas por ventanas semanales | `ideam_temperatura_diaria` |
| [NASA POWER](https://power.larc.nasa.gov/docs/services/api/temporal/daily/) | API pública de temperatura a 2 m, precipitación corregida y radiación solar | Diario desde 2024-01-01 para el punto de referencia de Medellín (6.2442, -75.5812), en UTC | `nasa_power_clima_diario` |
| [NOAA ONI](https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt) | Archivo público de texto con el Oceanic Niño Index | Serie histórica disponible en la fuente | `noaa_oni` |
| EnerAndes | Excel interno, una hoja por año | Requiere el archivo local indicado abajo | `enerandes_ventas_2023` … `enerandes_ventas_2026` |

NASA POWER se integra porque no requiere credenciales y aporta radiación solar, una variable útil para contextualizar el potencial de generación renovable junto con clima y mercado eléctrico. Es una estimación de una grilla global para un punto, no una medición de una estación local, por lo que no se debe tratar como equivalente directo a IDEAM. El IDEAM advierte que sus observaciones crudas pueden contener errores; deben validarse antes de usos sensibles. En NASA POWER, el valor de relleno `-999` debe tratarse como faltante en los análisis posteriores.

## Estructura del proyecto

```text
consultas/       Consultas SQL de ejemplo para DuckDB
  oro/           Consultas de negocio sobre el esquema estrella
dashboard/       Aplicación Streamlit, capturas y snapshot público de oro
data/
  bronze/        Parquet descargados (no versionados)
  silver/        Tablas limpias y cuarentenas (no versionadas)
  observatorio.duckdb Base DuckDB de la capa oro (no versionada)
  insumos/       Archivo Excel de EnerAndes usado por el pipeline
  sample/        Muestras CSV pequeñas de fuentes públicas
dbt/
  models/
    staging/     Lectura de las tablas plata
    marts/       Dimensiones y hechos de la capa oro
src/
  extract/       Un extractor por fuente
  silver/        Limpieza de EnerAndes y demás fuentes
  quality/       Esquemas Pandera y reporte de calidad
  config.py      Fechas, URLs, parámetros y rutas centrales
  pipeline.py    Extracción de las fuentes a bronce
  transformar.py Construcción reproducible de plata y oro
  generar_informe_final.py Generación del informe PDF desde DuckDB y calidad
  documentar_datos.py Exportación de muestras públicas y perfilamiento de bronce
  consultar.py   Ejecución de las consultas SQL
  perfilamiento.py Perfil reproducible de data/sample/
docs/            Reportes de calidad, perfilamiento y documentación dimensional
  informe_final.pdf Informe ejecutivo de hallazgos (10 páginas)
.github/workflows/pipeline.yml Pipeline automatizado con GitHub Actions
tests/           Pruebas automatizadas con pytest
```

La arquitectura implementada es `fuentes -> bronce -> plata -> oro -> análisis`. Bronce conserva el dato recibido y sus metadatos de linaje. Plata normaliza fechas, categorías, unidades y granularidad; valida las tablas con Pandera y preserva los datos no corregibles en cuarentena. Oro contiene el modelo dimensional creado por dbt y DuckDB. Los datos completos de `data/bronze/`, `data/silver/` y la base `.duckdb` se generan localmente y están excluidos de Git.

## Instalación y ejecución

Requiere Python y acceso a Internet para descargar las fuentes públicas.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si PowerShell bloquea la activación del entorno, permite scripts solo en la sesión actual:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

El archivo `ventas_enerandes_2023_2026.xlsx` se encuentra en `data/insumos/` y está incluido en el repositorio como insumo recreativo y educativo. Luego:

```powershell
python -m src.pipeline
python -m src.documentar_datos
python -m src.perfilamiento
python -m src.transformar
python -m src.consultar
python -m pytest
python -m src.exportar_oro
python -m src.generar_informe_final
```

`python -m src.pipeline` crea o actualiza los archivos bronce y puede tardar varios minutos. Con esos datos disponibles, `python -m src.transformar` ejecuta la limpieza de EnerAndes, XM, IDEAM, NOAA y NASA POWER, valida las tablas con Pandera, actualiza el reporte de calidad y ejecuta `dbt build` para crear plata y oro. Es el comando único para reproducir las transformaciones; no descarga datos de Internet.

`python -m src.generar_informe_final` genera `docs/informe_final.pdf` desde la base oro local y el reporte de calidad. Ejecútalo después de construir las capas plata y oro.

`src.documentar_datos` exporta a `data/sample/` las primeras 200 filas de cada Parquet disponible, incluidas las salidas de EnerAndes, y genera `docs/perfilamiento.md`. Vuelve a ejecutar este comando después de cada extracción para actualizar las muestras y el perfilamiento. El pipeline omite los Parquet existentes; para descargarlos de nuevo:

```powershell
python -m src.pipeline --forzar
```

El rango principal se configura en `src/config.py`. XM limita las consultas horarias y diarias a ventanas de hasta 30 días; IDEAM consulta y pagina ventanas semanales; el listado de recursos usa el endpoint `lists` sin fechas. NASA POWER consulta el intervalo completo de una vez. Las descargas de IDEAM y XM pueden tardar varios minutos.

## Muestras y perfilamiento

`docs/perfilamiento.md` contiene el perfil técnico de los Parquet públicos. `docs/reporte_calidad.md` registra las reglas aplicadas y las métricas antes/después de las transformaciones plata, incluyendo los motivos y conteos de cuarentena. `src.perfilamiento` resume muestras cortas; estas no permiten inferir tendencias anuales ni causalidad.

## Evidencia 2: calidad y modelo dimensional

La limpieza mensual de EnerAndes une las hojas 2023–2026. Convierte los formatos de fechas a `AAAA-MM`, interpreta las fechas completas de 2026 como día/mes/año, convierte MWh a kWh y normaliza municipios y categorías. Las demás fuentes convierten los valores y fechas a tipos nativos; XM horario queda en formato largo y NOAA asigna DJF a enero y calcula la fase ENSO. Cada esquema Pandera se valida antes de escribir plata.

El esquema oro contiene tres hechos:

| Hecho | Grano |
|---|---|
| `fact_ventas_mensual` | Mes, municipio, segmento y tipo de compra. |
| `fact_mercado_horario` | Fecha, hora y código de mercado. |
| `fact_generacion_recurso` | Fecha, hora y código de recurso/planta. |

Sus dimensiones son `dim_fecha`, `dim_mes`, `dim_hora`, `dim_municipio`, `dim_segmento` y `dim_recurso`. El [diagrama y los granos](docs/modelo_dimensional.md) y el [diccionario de datos](docs/diccionario_datos.md) describen las tablas y columnas.

### Resumen de calidad

Con los insumos bronce locales procesados en esta ejecución:

- EnerAndes: **4.184** filas recibidas; **4.007** filas limpias y **43** en cuarentena. Las filas en cuarentena tienen energía vacía o negativa; las filas exactas repetidas y las filas de total no se incorporan a plata.
- XM: las 24 horas por día se normalizaron en **8.456.856** filas para precio, demanda y generación. Las celdas vacías de generación permanecen como nulos; no se imputaron.
- `ListadoRecursos`: se conservaron **2.491** códigos únicos; dos registros duplicados exactos se consolidaron.
- IDEAM, NOAA ONI y NASA POWER se transformaron a sus esquemas plata validados con Pandera. Los **61** valores centinela `-999` de radiación NASA POWER se representan como faltantes.

El detalle medido por fuente se genera en [reporte_calidad.md](docs/reporte_calidad.md) al ejecutar `python -m src.transformar`.

### Consultas de negocio en oro

Las consultas están en [consultas/oro](consultas/oro) y se ejecutan junto con las consultas de bronce con `python -m src.consultar` después de construir oro.

**Energía, facturación y clientes reportados por año:**

| Año | Energía total (kWh) | Valor facturado (COP) | Clientes reportados |
|---:|---:|---:|---:|
| 2023 | 721.076.542 | 632.140.740.525 | 2.090.780 |
| 2024 | 736.644.762 | 704.851.180.051 | 2.092.393 |
| 2025 | 770.627.255 | 811.617.971.096 | 2.230.855 |
| 2026* | 595.266.845 | 675.627.970.398 | 1.734.300 |

Los clientes son sumas de los valores reportados en cada venta mensual, no un conteo de personas únicas. *2026 cubre los meses disponibles en los datos bronce.

**Precio y demanda promedio por fase ENSO (2024–2026):**

| Fase ENSO | Días | Precio promedio (COP/kWh) | Demanda promedio reportada |
|---|---:|---:|---:|
| El Niño | 244 | 661,30 | 9.753.759 |
| La Niña | 92 | 222,83 | 9.650.512 |
| Neutral | 668 | 425,65 | 9.516.068 |

**Cinco recursos con mayor generación acumulada reportada por XM:**

| Código | Recurso | Tipo | Generación reportada acumulada |
|---|---|---|---:|
| PES1 | ITUANGO | HIDRAULICA | 22.169.960.070,27 |
| SNCR | SAN CARLOS | HIDRAULICA | 16.795.075.358,31 |
| GVIO | GUAVIO | HIDRAULICA | 15.080.822.084,31 |
| SOG1 | SOGAMOSO | HIDRAULICA | 13.150.683.753,74 |
| CHVR | CHIVOR | HIDRAULICA | 9.795.368.502,08 |

La columna de generación conserva la unidad tal como la entrega XM; el resultado es una suma, no una conversión de unidades.

## Dashboard Streamlit

El dashboard lee los modelos de oro de `data/observatorio.duckdb`. Si esa base no existe, también puede consultar el snapshot Parquet publicado en `dashboard/data/gold/`. Para ejecutarlo localmente, primero construye las capas y luego inicia la aplicación:

```powershell
python -m src.pipeline
python -m src.transformar
python -m streamlit run dashboard/app.py
```

Incluye filtros de fecha, fase ENSO, municipio y segmento, y visualizaciones para las cinco preguntas del reto y la pregunta propia del equipo: volumen útil; relación ONI/lluvia/precio con rezagos; mezcla de generación; patrones de demanda y hora pico; exposición comercial por modalidad, municipio y segmento; y relación entre embalses, generación hidráulica y ENSO.

La historia local de embalses comienza en enero de 2024, así que no permite comparar con El Niño 2015–2016 ni con todo 2023. La lluvia IDEAM disponible empieza en enero de 2025 y no contiene delimitación de cuencas. Las ventas reportan valores facturados, no costos de compra ni tarifas contractuales; la valoración al precio spot es referencial, no un costo o ahorro real.

![Vista principal del dashboard](dashboard/dashboard.png)

![Análisis de clima y precio](dashboard/clima.png)

## Hallazgos e informe final

El informe completo, con contexto, arquitectura, calidad, una sección para cada pregunta de negocio, gráficos, recomendaciones y limitaciones, está en [docs/informe_final.pdf](docs/informe_final.pdf). El modelo dimensional se documenta en [docs/modelo_dimensional.md](docs/modelo_dimensional.md) y el detalle de columnas está en [docs/diccionario_datos.md](docs/diccionario_datos.md).

Hallazgos principales de las tablas oro disponibles:

- **Riesgo hídrico:** el volumen útil mensual llegó a **30,7 % en abril de 2024** y a **84,4 % en noviembre de 2025**. La serie XM comienza en 2024, por lo que no permite comparar numéricamente con 2015–2016 ni con todo 2023.
- **Clima y precio:** la mayor correlación ONI–precio en rezagos de 0–6 meses fue **r = 0,37 a dos meses**. Es una asociación descriptiva, no evidencia causal.
- **Generación:** la participación hidráulica reportada fue **63,0 % durante El Niño, 81,6 % durante La Niña y 75,0 % en Neutral**; los grupos incluyen 8, 3 y 22 meses, respectivamente.
- **Demanda:** la hora pico promedio fue **20:00**, con aproximadamente **10,91 millones** de unidades reportadas; el menor promedio fue a las 04:00.
- **Ventas y modalidad:** **22,2 %** de la energía se reportó como Bolsa y **77,8 %** como Contrato. Medellín concentra el mayor volumen absoluto de ventas en Bolsa, pero su porcentaje dentro del municipio es cercano al promedio.
- **Pregunta del equipo:** el volumen útil y la generación hidráulica promedio fueron mayores en los meses clasificados como La Niña; la cobertura de solo 3 meses de esa fase impide inferir causalidad o generalizar la diferencia.

El dashboard está publicado en [Streamlit Community Cloud](https://observatorio-energia-n6vzpwxnqbj3wfrnwmqt5u.streamlit.app/). El código, las capturas y el snapshot Parquet están en este repositorio.

## Pipeline automatizado

[![Pipeline de datos](https://github.com/Amdrez22IUD/observatorio-energia/actions/workflows/pipeline.yml/badge.svg?branch=main)](https://github.com/Amdrez22IUD/observatorio-energia/actions/workflows/pipeline.yml)

GitHub Actions ejecuta el pipeline al actualizar `main`, cada día a las 10:00 UTC y cuando se inicia manualmente desde la pestaña **Actions**. El workflow descarga bronce, transforma y valida plata, ejecuta `dbt build` y `pytest`, y publica las tablas de oro como el artefacto `tablas-oro-*` durante siete días.

Para reproducirlo localmente:

```powershell
python -m src.pipeline
python -m src.transformar
python -m pytest -q
python -m src.exportar_oro
```

Para usar un artefacto en el dashboard, descarga el artefacto más reciente desde **Actions** y extrae sus archivos Parquet en `data/gold/`. Si no existe `data/observatorio.duckdb`, Streamlit consulta esas tablas Parquet mediante DuckDB.

### Publicación web del dashboard

La aplicación se puede publicar gratis en [Streamlit Community Cloud](https://share.streamlit.io/), conectando la cuenta de GitHub y seleccionando este repositorio, la rama `main` y `dashboard/app.py`. Configura Python 3.13 en las opciones avanzadas. La carpeta `dashboard/data/gold/` contiene el snapshot Parquet versionado que usa la aplicación desplegada; no requiere secretos ni el archivo DuckDB.

Para actualizar el snapshot público, descarga los Parquet del artefacto de una ejecución exitosa de Actions, reemplaza los archivos de `dashboard/data/gold/` y sube ese cambio a `main`. La ejecución programada puede desactivarse después de reunir las ejecuciones exitosas requeridas; el snapshot del repositorio seguirá disponible para la aplicación.

### Videos de sustentación EA2

| Integrante | Enlace |
|---|---|
| Andrés Cuenta Personal | Pendiente |
| Andrés Mejía Peláez | [Video de sustentación EA2](https://drive.google.com/file/d/1m8cGoIUgWz3OU7RlUB35Z9nHFCqZxwLN/view?usp=drive_link) |

## Pruebas

Las pruebas no necesitan descargar datos ni conectarse a las APIs:

```powershell
python -m pytest
```

Cubren el aplanamiento de las respuestas de XM y NASA POWER, consultas a IDEAM, el flujo de extracción y la salida del perfilamiento.

## Entregables colaborativos

Cada integrante debe registrar al menos tres commits propios, abrir al menos un PR propio, completar su bitácora y entregar un video individual de máximo cinco minutos. Estos elementos los completa cada integrante; los commits y PR de una persona no sustituyen los de los demás.

La bitácora individual de Andrés Mejía Peláez está en [docs/bitacoras/Mejia_Andres.md](docs/bitacoras/Mejia_Andres.md).

Al finalizar la revisión y el merge de esta entrega, crear y publicar la etiqueta requerida:

```powershell
git tag final
git push origin final
```

### Sustentación de la actividad 1

[Ver el video de sustentación](https://drive.google.com/file/d/1nc-ePc2dakYezfVAF5iRt7wP4uL8f6E9/view?usp=sharing).

Para la entrega de la actividad 2, crear y publicar la etiqueta acordada:

```powershell
git tag ea2
git push origin ea2
```

## Uso de IA

Se utilizó GitHub Copilot en VS Code como apoyo para implementar y revisar extractores, reglas de calidad, pruebas, el dashboard Streamlit y la documentación, incluido el informe de hallazgos. El equipo verificó los resultados con pytest, dbt y las consultas sobre la capa oro; las conclusiones se limitan a la cobertura y calidad de los datos disponibles.
