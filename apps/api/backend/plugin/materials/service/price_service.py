"""材料价格服务 —— 改价必写历史（M2）。

「改价」的完整语义只有一条：**改材料价格时，同步往 `pm_price_history` 追加一行，
并把材料上的价格字段 + `price_source` 一起同步**。任何一个环节漏了都是静默的：

- 漏写历史 → 价格变了但没人知道是哪个来源、谁改的（审计链断）
- 漏同步 `price_source` → 材料上挂的还是上一个来源，界面上「价格来源」是错的

M2 只改 `in_price`（报入价）—— 报价确认（M4）和手工编辑（本接口）都走这一个字段。
其余价格字段（`market_price` / `out_price` / `price`）的改价跟踪留给 M4/M5。

事务归属：本服务**不提交**，`db` 是调用方的会话 —— 写历史要和写材料放在同一个事务里，
材料写失败时历史跟着回滚，否则会留下「历史有记录、材料没改」的孤行。
"""

from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from backend.plugin.materials.enums import PM_PRICE_FIELD_VALUES, PM_PRICE_SOURCE_TYPE_VALUES, PmPriceField
from backend.plugin.materials.model.material import PmMaterial
from backend.plugin.materials.model.price_history import PmPriceHistory


class PriceService:
    """改价留痕 + 同步材料价格的服务类"""

    @staticmethod
    async def apply_price_change(
        db: AsyncSession,
        *,
        material: PmMaterial,
        field: str,
        new_value: Decimal | None,
        source_type: str,
        source_no: str | None = None,
        source_id: int | None = None,
        operator_id: int | None = None,
        operator_name: str | None = None,
        remark: str | None = None,
    ) -> PmPriceHistory:
        """改一次价：追加一条 `pm_price_history`，并同步材料上的 `field` + `price_source`。

        - `old_value` 取材料**当前**的值（调用方无需另传改前值，避免「传的旧值」和
          「库里当前值」分叉）
        - `source_type` 必填（`QUOTE | SUBCON | MARKET | CONTRACT | MANUAL`），
          非法值直接抛错 —— 来源类型是审计链的地基，不能静默存一个拼错的串
        - 只追加：本方法没有 update / delete 路径

        :param db: 数据库会话（不提交，事务归调用方）
        :param material: 已加载的材料 ORM 对象（会被就地改 `field` / `price_source`）
        :param field: 被改的价格字段（`PmPriceField` 的 value）
        :param new_value: 新价格
        :param source_type: 来源类型
        :param source_no: 来源单号（报价单号等，手工改价可空）
        :param source_id: 来源行 ID（可空）
        :param operator_id: 操作人 ID
        :param operator_name: 操作人姓名
        :param remark: 备注
        :return: 新写的历史行
        """
        if field not in PM_PRICE_FIELD_VALUES:
            raise ValueError(f'未知价格字段 field={field!r}，只支持 {sorted(PM_PRICE_FIELD_VALUES)}')
        if source_type not in PM_PRICE_SOURCE_TYPE_VALUES:
            raise ValueError(f'未知价格来源 source_type={source_type!r}，只支持 {sorted(PM_PRICE_SOURCE_TYPE_VALUES)}')

        old_value = getattr(material, field)
        history = PmPriceHistory(
            material_id=material.id,
            material_code=material.code,
            field=field,
            old_value=old_value,
            new_value=new_value,
            source_type=source_type,
            source_no=source_no,
            source_id=source_id,
            operator_id=operator_id,
            operator_name=operator_name,
            remark=remark,
        )
        db.add(history)

        # 同步材料上的价格字段 + 来源。就地改 ORM 对象，随调用方事务一起提交
        setattr(material, field, new_value)
        material.price_source = source_type

        return history


price_service = PriceService()

#: M2 只跟踪报入价；其余字段见 `PmPriceField`
IN_PRICE = PmPriceField.in_price.value
