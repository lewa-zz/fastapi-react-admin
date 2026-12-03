insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000110, '项目管理', 'Project', '/project', 2, 'fe:folder', 0, null, 1, 1, '', null, null, now(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000101, 'WIR 台账', 'PluginWir', '/project/wir', 1, 'fe:book-open', 1, null, 1, 1, '', null, 2049629108299000110, now(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values
(2049629108299000102, '查询', 'QueryWir', null, 0, null, 2, 'wir:record:list', 1, 0, '', null, 2049629108299000101, now(), null),
(2049629108299000103, '新增', 'AddWir', null, 1, null, 2, 'wir:record:add', 1, 0, '', null, 2049629108299000101, now(), null),
(2049629108299000104, '修改', 'EditWir', null, 2, null, 2, 'wir:record:edit', 1, 0, '', null, 2049629108299000101, now(), null),
(2049629108299000105, '删除', 'DeleteWir', null, 3, null, 2, 'wir:record:del', 1, 0, '', null, 2049629108299000101, now(), null),
(2049629108299000106, '新增类型', 'AddWirType', null, 4, null, 2, 'wir:type:add', 1, 0, '', null, 2049629108299000101, now(), null),
(2049629108299000107, '修改类型', 'EditWirType', null, 5, null, 2, 'wir:type:edit', 1, 0, '', null, 2049629108299000101, now(), null),
(2049629108299000108, '删除类型', 'DeleteWirType', null, 6, null, 2, 'wir:type:del', 1, 0, '', null, 2049629108299000101, now(), null),
(2049629108299000109, '导入', 'ImportWir', null, 7, null, 2, 'wir:import', 1, 0, '', null, 2049629108299000101, now(), null),
(2049629108299000111, '导出', 'ExportWirRecord', null, 8, null, 2, 'wir:export', 1, 0, '', null, 2049629108299000101, now(), null);

insert into sys_role (id, code, name, status, is_filter_scopes, remark, created_time, updated_time)
values
(4000000000000000014, 'PMXWIR_001', 'WIR 审核', 1, true, 'WIR 业务流程的 PMX 审核角色', now(), null),
(4000000000000000015, 'CB', 'CB 审核', 1, true, 'WIR 业务流程的 CB 审核角色', now(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000112, '发起流程', 'StartWirFlow', null, 9, null, 2, 'wir:record:start', 1, 0, '', null, 2049629108299000101, now(), null);

insert into sys_role_menu (id, role_id, menu_id)
values
(4000000000000000099, 2048601269345583104, 2049629108299000112),
(4000000000000000100, 4000000000000000014, 2049629108299000112);

insert into sys_role_menu (id, role_id, menu_id)
values
(4000000000000000101, 2048601269345583104, 2049629108299000102),
(4000000000000000102, 4000000000000000014, 2049629108299000102),
(4000000000000000103, 2048601269345583104, 2049629108299000103),
(4000000000000000104, 4000000000000000014, 2049629108299000103),
(4000000000000000105, 2048601269345583104, 2049629108299000104),
(4000000000000000106, 4000000000000000014, 2049629108299000104),
(4000000000000000107, 2048601269345583104, 2049629108299000105),
(4000000000000000108, 4000000000000000014, 2049629108299000105),
(4000000000000000109, 2048601269345583104, 2049629108299000106),
(4000000000000000110, 4000000000000000014, 2049629108299000106),
(4000000000000000111, 2048601269345583104, 2049629108299000107),
(4000000000000000112, 4000000000000000014, 2049629108299000107),
(4000000000000000113, 2048601269345583104, 2049629108299000108),
(4000000000000000114, 4000000000000000014, 2049629108299000108),
(4000000000000000115, 2048601269345583104, 2049629108299000109),
(4000000000000000116, 4000000000000000014, 2049629108299000109),
(4000000000000000117, 2048601269345583104, 2049629108299000111),
(4000000000000000118, 4000000000000000014, 2049629108299000111);

insert into sys_role_menu (id, role_id, menu_id)
values
(4000000000000000119, 4000000000000000014, 2049629108253622302),
(4000000000000000120, 4000000000000000015, 2049629108253622302);
