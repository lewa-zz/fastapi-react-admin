"""工单任务示例模型。

表 `example_work_order` 是「业务审批」的业务表：工单数据（标题 / 描述 / 优先级）
存在这里，审批流程只记「审批走到哪」。流程到终态时，`handler.WorkOrderHandler.on_finished`
把结果写回 `status`（pending → approved / rejected）。

🔴 不要给会被 `paging_data()` 分页的模型加 relationship —— 序列化会碰未加载的
关系属性 → MissingGreenlet → 列表 500（WIR 的 `wir_type` 踩过）。
"""

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.enums import StrEnum
from backend.common.model import Base, UniversalStr, UniversalText, id_key


class WorkOrderStatus(StrEnum):
    """工单状态：由审批流程的结束回调驱动"""

    pending = 'pending'  # 待审批（发起后、结束前）
    approved = 'approved'  # 审批通过
    rejected = 'rejected'  # 审批驳回


class WorkOrderPriority(StrEnum):
    high = 'high'
    medium = 'medium'
    low = 'low'


class WorkOrder(Base):
    """工单任务示例"""

    __tablename__ = 'example_work_order'

    # ⚠️ 列的声明顺序：带默认值的列不能排在无默认值前面。`id` 靠 `sort_order=-999` 最前，
    # 其余按「必填 → 可空 → 带默认值」排。
    id: Mapped[id_key] = mapped_column(init=False)
    title: Mapped[str] = mapped_column(UniversalStr(128), comment='工单标题')
    description: Mapped[str | None] = mapped_column(UniversalText, default=None, comment='工单描述')
    #: 发起人填的优先级，存字符串；审批人可以在审批时改（见 flow.py 的字段权限）
    priority: Mapped[str] = mapped_column(UniversalStr(16), default='medium', comment='优先级')
    #: 由流程结束回调更新：pending → approved / rejected
    status: Mapped[str] = mapped_column(UniversalStr(16), default='pending', index=True, comment='审批状态')
    #: 审批实例 ID（发起后回填），工单据此反查审批进度
    instance_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None, comment='审批实例 ID')
