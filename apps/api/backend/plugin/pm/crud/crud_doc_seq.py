from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.common.security.data_scope import DataScopedCRUD
from backend.plugin.pm.model import PmDocSeq


class CRUDDocSeq(DataScopedCRUD[PmDocSeq]):
    """单据编号序列的数据库操作类"""

    #: 显式豁免数据权限 —— 序列是**系统级基础数据**（同 `sys_config` / `CRUDStorage`），
    #: 表里没有部门 / 归属人维度。继承默认值（过滤）只有 fail-closed 一种效果：
    #: 「开了过滤但一个范围都没配」的角色抢号会直接炸，而抢号发生在 M3 单据创建的
    #: **事务里** —— 表现是「建单据 500」，没人会想到是数据权限
    #: （同 `plugin/materials/crud/crud_material.py` 的失败方式）。
    #:
    #: 这条豁免要同时登记在 `app/admin/tests/security/test_data_scope_coverage.py: EXEMPT`，
    #: 两边不一致那条守卫会红。
    data_scope_enabled = False

    async def get_for_update(
        self,
        db: AsyncSession,
        *,
        project: str,
        dc: str,
        pack: str,
        doc_type: str,
    ) -> PmDocSeq | None:
        """取这一条序列并加**行锁**（PostgreSQL / MySQL: `SELECT … FOR UPDATE`）

        🔴 这里刻意**不用** `select_model_by_column`：那个方法没有 `FOR UPDATE`。
        并发抢号靠的就是这把锁 —— 两个事务同时读到 `next_val=5`，谁都写回 6，于是同一个
        号被发两次。

        ⚠️ **SQL Server 上这条锁不生效**：T-SQL 没有 `SELECT … FOR UPDATE`，
        SQLAlchemy 的 mssql 方言会把它编译成普通 SELECT（不报错）。那边的并发保护只剩
        「建行撞唯一索引 → 重试」那一条，改号阶段的撞号要等 M3 的**业务表唯一索引**
        在提交时拦下来（那时会是一个 500，需要上层重试）。本仓库的生产库是 PostgreSQL。

        :param db: 数据库会话
        :param project: 项目代号
        :param dc: 数据中心代号
        :param pack: 标段
        :param doc_type: 单据类型
        :return: 序列行；不存在返回 None
        """
        stmt: Select = (
            select(self.model)
            .where(
                self.model.project == project,
                self.model.dc == dc,
                self.model.pack == pack,
                self.model.doc_type == doc_type,
                self.model.deleted == 0,
            )
            .with_for_update()
        )
        return (await db.execute(stmt)).scalar_one_or_none()

    async def get_row(
        self,
        db: AsyncSession,
        *,
        project: str,
        dc: str,
        pack: str,
        doc_type: str,
    ) -> PmDocSeq | None:
        """取这一条序列（**不加锁**，只读预览用）"""
        stmt: Select = select(self.model).where(
            self.model.project == project,
            self.model.dc == dc,
            self.model.pack == pack,
            self.model.doc_type == doc_type,
            self.model.deleted == 0,
        )
        return (await db.execute(stmt)).scalar_one_or_none()

    async def get_select(
        self, *, dc: str | None = None, pack: str | None = None, doc_type: str | None = None
    ) -> Select:
        """列表查询（三条筛选都可空 = 全部）

        ⚠️ 排序写在 CRUD 里而不是接口层：SQL Server 的 `OFFSET/FETCH` **强制**要求
        `ORDER BY`，接口层再排就晚了（同 `plugin/materials/crud/crud_material.py:39`）。
        按 `id` 升序 = 种子写入顺序（DC1→DC5、MAIN/FITOUT、AUT/QIN/QTN），列表看着是
        按楼栋分组的，不用额外排序键。
        """
        filters: dict = {'deleted': 0}
        if dc is not None:
            filters['dc'] = dc
        if pack is not None:
            filters['pack'] = pack
        if doc_type is not None:
            filters['doc_type'] = doc_type
        return await self.select_order('id', 'asc', **filters)

    @staticmethod
    def consume(row: PmDocSeq) -> int:
        """用掉当前号：返回 `next_val` 并把计数器写回 +1

        只改内存里的属性，落库靠调用方会话提交（服务层不提交 —— 发号要和「写单据」
        在同一个事务里，单据写失败时号必须跟着回滚，否则空号）。
        """
        seq = row.next_val
        row.next_val = seq + 1
        return seq


doc_seq_dao: CRUDDocSeq = CRUDDocSeq(PmDocSeq)
