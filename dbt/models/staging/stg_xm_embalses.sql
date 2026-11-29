select
    cast(fecha as date) as fecha,
    cast(id as varchar) as codigo_sistema,
    cast(porcentaje_util as double) as porcentaje_util
from {{ source('plata', 'xm_embalses_diarios') }}
