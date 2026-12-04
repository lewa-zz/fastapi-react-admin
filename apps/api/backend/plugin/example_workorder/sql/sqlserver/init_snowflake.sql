insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000301, '工单任务', 'PluginWorkOrder', '/project/work-order', 3, 'fe:clipboard-check', 1, null, 1, 1, '', null, 2049629108299000110, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values
(2049629108299000302, '查询', 'QueryWorkOrder', null, 0, null, 2, 'workorder:list', 1, 0, '', null, 2049629108299000301, GETDATE(), null),
(2049629108299000303, '发起工单', 'AddWorkOrder', null, 1, null, 2, 'workorder:add', 1, 0, '', null, 2049629108299000301, GETDATE(), null);
