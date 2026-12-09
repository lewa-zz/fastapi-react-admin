"""单据编号（M1）的枚举。

⚠️ 本仓的 `StrEnum` 是 `(str, Enum)` 老写法（`common/enums.py:31`）——
`str(PmPack.fitout)` / f-string 拿到的是 `PmPack.fitout` 而不是 `FITOUT`
（`common/security/AGENTS.md:220` 记过这个坑）。落库、拼编号一律取 `.value`。
"""

from backend.common.enums import StrEnum


class PmPack(StrEnum):
    """标段"""

    main = 'MAIN'
    fitout = 'FITOUT'


class PmDocType(StrEnum):
    """单据类型"""

    aut = 'AUT'
    qin = 'QIN'
    qtn = 'QTN'


#: 校验用：`'MAIN' in PmPack` 在 Python 3.12+ 才按值判，跨版本行为不一致，
#: 所以统一拿这两份 value 集合比（`service/doc_seq_service.py: build_prefix`）。
PM_PACK_VALUES = frozenset(item.value for item in PmPack)
PM_DOC_TYPE_VALUES = frozenset(item.value for item in PmDocType)
