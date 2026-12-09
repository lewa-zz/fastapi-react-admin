"""材料价格相关的枚举。

⚠️ 本仓的 `StrEnum` 是 `(str, Enum)` 老写法（`common/enums.py:31`）——
`str(...)` / f-string 拿到的是 `PmPriceSourceType.quote` 而不是 `QUOTE`
（`common/security/AGENTS.md:220` 记过这个坑）。落库、比对一律取 `.value`。
"""

from backend.common.enums import StrEnum


class PmPriceSourceType(StrEnum):
    """价格来源类型（`pm_price_history.source_type` / `pm_material.price_source`）。"""

    quote = 'QUOTE'
    subcon = 'SUBCON'
    market = 'MARKET'
    contract = 'CONTRACT'
    manual = 'MANUAL'


class PmPriceField(StrEnum):
    """价格字段（`pm_price_history.field`）。M2 只落 `in_price`，其余留给 M4/M5。"""

    market_price = 'market_price'
    in_price = 'in_price'
    out_price = 'out_price'
    price = 'price'


#: 校验用：Python 3.12+ 才按值判 `'MANUAL' in PmPriceSourceType`，跨版本行为不一致，
#: 统一拿 value 集合比（同 `plugin/pm/enums.py`）。
PM_PRICE_SOURCE_TYPE_VALUES = frozenset(item.value for item in PmPriceSourceType)
PM_PRICE_FIELD_VALUES = frozenset(item.value for item in PmPriceField)
