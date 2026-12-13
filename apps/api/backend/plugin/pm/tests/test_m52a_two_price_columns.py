"""M5.2a：报价行两列价（材料单价 + 人工单价）的模型 / DTO 字段。

模型加 5 列（material_unit_price / labor_unit_price / labor_match_state /
labor_in_price_snapshot / labor_markup_rate），unit_price 语义改为综合价；
`GetPmQuoteItemDetail` 补 `source_item_id` + 5 个新字段（source_item_id 之前只落库不进 DTO）。

迁移回填（material_unit_price=unit_price、labor_unit_price=0）由
`pm000010` 的 upgrade 完成，这里只锁字段存在性；回填正确性在迁移链验证
（`test_model_matches_migrations` + 手工 downgrade/upgrade）里对账。
"""

from __future__ import annotations

from backend.plugin.pm.model import PmQuoteItem
from backend.plugin.pm.schema.quote import AddPmQuoteItemParam, GetPmQuoteItemDetail, UpdatePmQuoteItemParam

_NEW_COLS = (
    'material_unit_price',
    'labor_unit_price',
    'labor_match_state',
    'labor_in_price_snapshot',
    'labor_markup_rate',
)


def test_quote_item_model_declares_two_price_columns() -> None:
    """模型声明了 5 个新列，旧列（unit_price / match_state / markup_rate）保留。"""
    names = {c.name for c in PmQuoteItem.__table__.columns}
    for name in _NEW_COLS:
        assert name in names, f'{name} 不在 pm_quote_item 模型里'
    assert 'unit_price' in names
    assert 'match_state' in names
    assert 'markup_rate' in names


def test_get_item_detail_carries_source_item_id_and_two_price_fields() -> None:
    """GetPmQuoteItemDetail 带 source_item_id + 5 个新字段。"""
    fields = set(GetPmQuoteItemDetail.model_fields)
    for name in ('source_item_id', *_NEW_COLS):
        assert name in fields, f'{name} 不在 GetPmQuoteItemDetail 里'


def test_add_and_update_item_params_accept_two_prices() -> None:
    """加行 / 改行入参都能收两列价（unit_price 保留为综合价，后端重算）。"""
    for schema in (AddPmQuoteItemParam, UpdatePmQuoteItemParam):
        fields = set(schema.model_fields)
        assert 'material_unit_price' in fields, f'{schema.__name__} 缺 material_unit_price'
        assert 'labor_unit_price' in fields, f'{schema.__name__} 缺 labor_unit_price'
        assert 'unit_price' in fields, f'{schema.__name__} 缺 unit_price（综合价）'
