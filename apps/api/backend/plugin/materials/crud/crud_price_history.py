from sqlalchemy import Select, select

from backend.common.security.data_scope import DataScopedCRUD
from backend.plugin.materials.model.price_history import PmPriceHistory


class CRUDPmPriceHistory(DataScopedCRUD[PmPriceHistory]):
    """价格历史的数据操作类。

    append-only：没有 create / update / delete 入口，只有「按材料查历史」这一条读。
    """

    #: 显式豁免数据权限 —— 历史挂在材料（项目级共享主数据）下，没有部门 / 归属人维度
    #: （同 `CRUDPmMaterial`）。继承默认值（过滤）只有 fail-closed 一种效果。
    data_scope_enabled = False

    def get_select(self, *, material_id: int) -> Select:
        """按材料查历史，`(material_id, id)` 升序 = 时间序（索引 `ix_..._material_id_id`）"""
        return (
            select(PmPriceHistory)
            .where(PmPriceHistory.material_id == material_id, PmPriceHistory.deleted == 0)
            .order_by(PmPriceHistory.id.asc())
        )


pm_price_history_dao = CRUDPmPriceHistory(PmPriceHistory)
