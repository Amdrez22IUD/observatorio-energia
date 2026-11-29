with estaciones as (
    select
        codigo_estacion,
        nombre_estacion,
        municipio,
        latitud,
        longitud
    from {{ ref('stg_ideam_precipitacion') }}

    union all

    select
        codigo_estacion,
        nombre_estacion,
        municipio,
        latitud,
        longitud
    from {{ ref('stg_ideam_temperatura') }}
)
select
    codigo_estacion,
    first(nombre_estacion order by nombre_estacion) as nombre_estacion,
    first(municipio order by municipio) as municipio,
    first(latitud order by latitud nulls last) as latitud,
    first(longitud order by longitud nulls last) as longitud
from estaciones
where codigo_estacion is not null
group by codigo_estacion
