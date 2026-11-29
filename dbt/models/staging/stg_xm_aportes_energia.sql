select
    cast(fecha as date) as fecha,
    cast(id as varchar) as codigo_sistema,
    cast(aportes_energia as double) as aportes_energia
from {{ source('plata', 'xm_aportes_energia_diarios') }}
