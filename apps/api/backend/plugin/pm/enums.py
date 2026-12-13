"""项目管理插件的枚举（M1 编号 + M3 SI / 往来单位 / 邮件日志）。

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


class PmSiStatus(StrEnum):
    """SI 指令单状态（存英文码，中文标签走 i18n）"""

    draft = 'DRAFT'
    issued = 'ISSUED'
    closed = 'CLOSED'


class PmSiFileKind(StrEnum):
    """SI 附件的类型"""

    order = 'ORDER'
    attach = 'ATTACH'
    reply = 'REPLY'


class PmPartyRole(StrEnum):
    """往来单位角色"""

    subcon = 'SUBCON'
    consultant = 'CONSULTANT'
    owner = 'OWNER'
    other = 'OTHER'


class PmMailBizType(StrEnum):
    """邮件日志关联的业务类型"""

    si = 'SI'
    quote = 'QUOTE'


class PmMailResult(StrEnum):
    """邮件发送结果"""

    ok = 'OK'
    fail = 'FAIL'


class PmQuoteDirection(StrEnum):
    """报价单方向"""

    in_ = 'IN'
    out = 'OUT'


class PmQuoteStatus(StrEnum):
    """报价单状态（存英文码，中文标签走 i18n）"""

    draft = 'DRAFT'
    confirmed = 'CONFIRMED'
    sent = 'SENT'
    closed = 'CLOSED'


class PmQuoteItemType(StrEnum):
    """报价行类型 —— 「材料部分 / 工作量部分」两段靠它区分，不另加 section 列"""

    material = 'MATERIAL'
    work = 'WORK'


class PmMatchState(StrEnum):
    """报价行匹配状态（标红状态进库，方案 §2.5）"""

    matched = 'MATCHED'
    no_material = 'NO_MATERIAL'
    price_update = 'PRICE_UPDATE'
    price_conflict = 'PRICE_CONFLICT'
    #: 主数据单位与单据行单位不一致（金额留空进待确认，不走 PRICE_CONFLICT）
    unit_mismatch = 'UNIT_MISMATCH'


#: 校验用：`'MAIN' in PmPack` 在 Python 3.12+ 才按值判，跨版本行为不一致，
#: 所以统一拿这两份 value 集合比（`service/doc_seq_service.py: build_prefix`）。
PM_PACK_VALUES = frozenset(item.value for item in PmPack)
PM_DOC_TYPE_VALUES = frozenset(item.value for item in PmDocType)
PM_SI_STATUS_VALUES = frozenset(item.value for item in PmSiStatus)
PM_SI_FILE_KIND_VALUES = frozenset(item.value for item in PmSiFileKind)
PM_PARTY_ROLE_VALUES = frozenset(item.value for item in PmPartyRole)
PM_MAIL_BIZ_TYPE_VALUES = frozenset(item.value for item in PmMailBizType)
PM_MAIL_RESULT_VALUES = frozenset(item.value for item in PmMailResult)
PM_QUOTE_DIRECTION_VALUES = frozenset(item.value for item in PmQuoteDirection)
PM_QUOTE_STATUS_VALUES = frozenset(item.value for item in PmQuoteStatus)
PM_QUOTE_ITEM_TYPE_VALUES = frozenset(item.value for item in PmQuoteItemType)
PM_MATCH_STATE_VALUES = frozenset(item.value for item in PmMatchState)
