"""PM 单据编号序列模型。

一行 = **一条独立的计数器**，唯一键是 `(project, dc, pack, doc_type)`：

| 维度 | 取值 | 说明 |
|---|---|---|
| `project` | `BKK03` | 编号第一段 |
| `dc` | `DC1`–`DC5` | 数据中心 |
| `pack` | `MAIN` / `FITOUT` | 标段。**MAIN 在编号里不出现**，FITOUT 要出现 |
| `doc_type` | `AUT` / `QIN` / `QTN` | 单据类型（授权 / 询价 / 报价） |

编号格式（拼接在 `service/doc_seq_service.py: build_prefix / format_number`）：

```
主楼    BKK03-<DC>-DRT-<KIND>-<NNN>
FITOUT  BKK03-<DC>-FITOUT-DRT-<KIND>-<NNN>
```

🔴 **`next_val` 的语义是「下一个要发出去的号」**，不是「已经发了多少」。
所以历史最大号是 003 的序列，种子值是 **4**（`plugin/pm/sql/*/init_snowflake.sql`
与迁移 `pm000001seq` 同一套值）。差一就会重发历史号或空一号，两种都不报错。

⚠️ `prefix` 是**冗余列**（可以由其余四列算出来）。留着是因为：编号前一段要出现在
列表页和导出表里，让 M3/M5 的查询不必在 Python 侧重算一遍；它的写入点只有
`DocSeqService._take()` 建行那一处，不存在「改了格式忘了刷新存量行」的分叉面。

⚠️ 唯一约束**不含 `deleted`**（与 `pm_material` 的口径不同）。理由：四列全 NOT NULL，
三方言语义一致；而且序列行不通过界面删除（没有 CRUD 入口），软删分支走不到。

🔴 **不要给这个模型加 relationship。** `paging_data()` 序列化会碰未加载的关系属性 →
SQLAlchemy 惰性加载 → asyncpg 已离开 greenlet 上下文 → `MissingGreenlet` → 列表 500
（`plugin/materials/model/material.py` 记过同一条）。
"""

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, UniversalStr, id_key


class PmDocSeq(Base):
    """BKK03 单据编号序列"""

    __tablename__ = 'pm_doc_seq'
    __table_args__ = (
        sa.UniqueConstraint('project', 'dc', 'pack', 'doc_type', name='uk_pm_doc_seq_key'),
        {'comment': 'BKK03 单据编号序列'},
    )

    # ⚠️ 列的**声明顺序**受 `MappedAsDataclass` 约束：带默认值的列不能排在不带默认值的
    # 列前面（否则 `non-default argument follows default argument`）。
    # `id` 靠 `sort_order=-999` 排最前，其余按「必填 → 带默认值」排。
    id: Mapped[id_key] = mapped_column(init=False)
    project: Mapped[str] = mapped_column(UniversalStr(32), comment='项目代号（BKK03）')
    dc: Mapped[str] = mapped_column(UniversalStr(16), comment='数据中心代号（DC1–DC5）')
    pack: Mapped[str] = mapped_column(UniversalStr(16), comment='标段（MAIN 主楼 / FITOUT）')
    doc_type: Mapped[str] = mapped_column(UniversalStr(16), comment='单据类型（AUT 授权 / QIN 询价 / QTN 报价）')
    #: 编号前缀，不含序号：`BKK03-DC1-DRT-AUT` / `BKK03-DC1-FITOUT-DRT-AUT`
    prefix: Mapped[str] = mapped_column(UniversalStr(64), comment='编号前缀（不含序号）')
    next_val: Mapped[int] = mapped_column(default=1, comment='下一个要发出的序号（001 起）')
