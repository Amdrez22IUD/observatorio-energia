with hidrologia as (
    select
        coalesce(embalses.fecha, aportes.fecha) as fecha,
        coalesce(embalses.codigo_sistema, aportes.codigo_sistema) as codigo_sistema,
        embalses.porcentaje_util,
        aportes.aportes_energia
    from {{ ref('stg_xm_embalses') }} as embalses
    full outer join {{ ref('stg_xm_aportes_energia') }} as aportes
        on embalses.fecha = aportes.fecha
        and embalses.codigo_sistema = aportes.codigo_sistema
)
select
    fecha_dim.fecha_id,
    hidrologia.codigo_sistema,
    hidrologia.porcentaje_util,
    hidrologia.aportes_energia
from hidrologia
join {{ ref('dim_fecha') }} as fecha_dim
    on hidrologia.fecha = fecha_dim.fecha
