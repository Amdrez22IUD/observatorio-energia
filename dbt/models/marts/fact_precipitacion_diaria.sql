select
    fecha_dim.fecha_id,
    precipitacion.codigo_estacion,
    precipitacion.precipitacion_mm,
    precipitacion.n_observaciones
from {{ ref('stg_ideam_precipitacion') }} as precipitacion
join {{ ref('dim_fecha') }} as fecha_dim
    on precipitacion.fecha = fecha_dim.fecha
join {{ ref('dim_estacion') }} as estacion
    on precipitacion.codigo_estacion = estacion.codigo_estacion
