"""WIR 审核角色（PMXWIR_001 / CB）补 `sys:file:upload` 授权

Revision ID: wir000000fileupload
Revises: wf000000bizidx
Create Date: 2026-12-04 12:30:00.000000+07:00

背景：走升级路径的库里，PMXWIR_001 / CB 两个审核角色由数据迁移
`wir000000workflow` 创建 / 认领（ID 用 `DATA_MIGRATION_PK_BASE + 300_010/11`），
而 `plugin/wir/sql/*/init_snowflake.sql` 末尾给这两个角色写的
`sys:file:upload` 授权，用的却是种子专用的角色 ID（方言相关的
`3000000000000000014/15` 或 `4000000000000000014/15`）——升级库上对不上号，
种子又只在 `fba init` 跑一次，于是这条授权漏了。

后果：WIR 流程第二步（PMX 上传改后 PDF）、第三步（CB 上传签名 PDF）都把附件
字段设成必填，而 `POST /sys/files/upload` 挂 `sys:file:upload`，缺授权就 403。

`wir000000docstatus` 里其实已经补过这两条（`grant_menu(... UploadSysFile)`），
但本机开发库是在那两行写进文件之前就 `upgrade` 到该 revision 的，所以没执行到。
这条新迁移按 `role.code` + 菜单业务键幂等补上（已存在不重复插），既修
「升级早于该行落地的库」，对「已经带上的库」也无害。

⚠️ CB 角色只有 `sys:file:upload`、没有 `wir:record:*` 是**种子口径**（CB 是纯审核
角色，只在上传签名 PDF 时需要上传权限，不碰台账菜单），不是另一处遗漏 —— 见
`plugin/wir/sql/*/init_snowflake.sql`：CB 只拿到 `sys:file:upload` 一条授权。
"""

from alembic import op

from backend.plugin.core import check_plugin_installed
from backend.utils.data_migration import (
    DATA_MIGRATION_PK_BASE,
    delete_by_key,
    grant_menu,
    scalar,
    seeded_pk_mode,
)

# revision identifiers, used by Alembic.
revision = 'wir000000fileupload'
down_revision = 'wf000000bizidx'
branch_labels = None
depends_on = None

#: 上传菜单：`sys_menu.perms = 'sys:file:upload'`、`name = 'UploadSysFile'`
#: （三个方言的 `sys_menu` 共用同一套 ID，`name` 跨环境稳定）
_UPLOAD_MENU = 'UploadSysFile'
#: 审核角色（`sys_role.code` 是跨环境稳定键）
_PMX_ROLE_CODE = 'PMXWIR_001'
_CB_ROLE_CODE = 'CB'


def upgrade() -> None:
    if not seeded_pk_mode():
        return  # 自增主键模式没有基础种子，也没有「种子没同步」这个问题
    if not check_plugin_installed('wir'):
        return  # 插件没装就没有这两个审核角色
    conn = op.get_bind()
    # 幂等：grant_menu 按 (role_id, menu_id) 判存在，已授权不重复插
    grant_menu(conn, row_id=DATA_MIGRATION_PK_BASE + 500_500, role_code=_PMX_ROLE_CODE, menu_name=_UPLOAD_MENU)
    grant_menu(conn, row_id=DATA_MIGRATION_PK_BASE + 500_501, role_code=_CB_ROLE_CODE, menu_name=_UPLOAD_MENU)


def downgrade() -> None:
    if not seeded_pk_mode():
        return
    if not check_plugin_installed('wir'):
        return
    conn = op.get_bind()
    menu_id = scalar(conn, 'sys_menu', 'id', name=_UPLOAD_MENU)
    if menu_id is None:
        return
    for code in (_PMX_ROLE_CODE, _CB_ROLE_CODE):
        role_id = scalar(conn, 'sys_role', 'id', code=code)
        if role_id is not None:
            delete_by_key(conn, 'sys_role_menu', role_id=role_id, menu_id=menu_id)
