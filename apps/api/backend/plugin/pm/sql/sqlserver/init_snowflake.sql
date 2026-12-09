insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000701, N'单据编号', 'PluginPmDocSeq', '/project/pm/doc-seq', 4, 'fe:hash', 1, null, 1, 1, '', null, 2049629108299000110, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000702, N'查询', 'QueryPmDocSeq', null, 0, null, 2, 'pm:docseq:list', 1, 0, '', null, 2049629108299000701, GETDATE(), null);

insert into pm_doc_seq (id, project, dc, pack, doc_type, prefix, next_val, deleted, created_time, updated_time)
values
(2049629108299000901, 'BKK03', 'DC1', 'MAIN', 'AUT', 'BKK03-DC1-DRT-AUT', 4, 0, GETDATE(), null),
(2049629108299000902, 'BKK03', 'DC1', 'MAIN', 'QIN', 'BKK03-DC1-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000903, 'BKK03', 'DC1', 'MAIN', 'QTN', 'BKK03-DC1-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000904, 'BKK03', 'DC1', 'FITOUT', 'AUT', 'BKK03-DC1-FITOUT-DRT-AUT', 7, 0, GETDATE(), null),
(2049629108299000905, 'BKK03', 'DC1', 'FITOUT', 'QIN', 'BKK03-DC1-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000906, 'BKK03', 'DC1', 'FITOUT', 'QTN', 'BKK03-DC1-FITOUT-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000907, 'BKK03', 'DC2', 'MAIN', 'AUT', 'BKK03-DC2-DRT-AUT', 9, 0, GETDATE(), null),
(2049629108299000908, 'BKK03', 'DC2', 'MAIN', 'QIN', 'BKK03-DC2-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000909, 'BKK03', 'DC2', 'MAIN', 'QTN', 'BKK03-DC2-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000910, 'BKK03', 'DC2', 'FITOUT', 'AUT', 'BKK03-DC2-FITOUT-DRT-AUT', 1, 0, GETDATE(), null),
(2049629108299000911, 'BKK03', 'DC2', 'FITOUT', 'QIN', 'BKK03-DC2-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000912, 'BKK03', 'DC2', 'FITOUT', 'QTN', 'BKK03-DC2-FITOUT-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000913, 'BKK03', 'DC3', 'MAIN', 'AUT', 'BKK03-DC3-DRT-AUT', 3, 0, GETDATE(), null),
(2049629108299000914, 'BKK03', 'DC3', 'MAIN', 'QIN', 'BKK03-DC3-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000915, 'BKK03', 'DC3', 'MAIN', 'QTN', 'BKK03-DC3-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000916, 'BKK03', 'DC3', 'FITOUT', 'AUT', 'BKK03-DC3-FITOUT-DRT-AUT', 2, 0, GETDATE(), null),
(2049629108299000917, 'BKK03', 'DC3', 'FITOUT', 'QIN', 'BKK03-DC3-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000918, 'BKK03', 'DC3', 'FITOUT', 'QTN', 'BKK03-DC3-FITOUT-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000919, 'BKK03', 'DC4', 'MAIN', 'AUT', 'BKK03-DC4-DRT-AUT', 3, 0, GETDATE(), null),
(2049629108299000920, 'BKK03', 'DC4', 'MAIN', 'QIN', 'BKK03-DC4-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000921, 'BKK03', 'DC4', 'MAIN', 'QTN', 'BKK03-DC4-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000922, 'BKK03', 'DC4', 'FITOUT', 'AUT', 'BKK03-DC4-FITOUT-DRT-AUT', 1, 0, GETDATE(), null),
(2049629108299000923, 'BKK03', 'DC4', 'FITOUT', 'QIN', 'BKK03-DC4-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000924, 'BKK03', 'DC4', 'FITOUT', 'QTN', 'BKK03-DC4-FITOUT-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000925, 'BKK03', 'DC5', 'MAIN', 'AUT', 'BKK03-DC5-DRT-AUT', 1, 0, GETDATE(), null),
(2049629108299000926, 'BKK03', 'DC5', 'MAIN', 'QIN', 'BKK03-DC5-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000927, 'BKK03', 'DC5', 'MAIN', 'QTN', 'BKK03-DC5-DRT-QTN', 1, 0, GETDATE(), null),
(2049629108299000928, 'BKK03', 'DC5', 'FITOUT', 'AUT', 'BKK03-DC5-FITOUT-DRT-AUT', 1, 0, GETDATE(), null),
(2049629108299000929, 'BKK03', 'DC5', 'FITOUT', 'QIN', 'BKK03-DC5-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
(2049629108299000930, 'BKK03', 'DC5', 'FITOUT', 'QTN', 'BKK03-DC5-FITOUT-DRT-QTN', 1, 0, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000401, N'指令单', 'PluginPmSi', '/project/pm/si', 2, 'fe:file-text', 1, null, 1, 1, '', null, 2049629108299000110, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000402, N'查询', 'QueryPmSi', null, 0, null, 2, 'pm:si:list', 1, 0, '', null, 2049629108299000401, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000403, N'发起', 'AddPmSi', null, 1, null, 2, 'pm:si:add', 1, 0, '', null, 2049629108299000401, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000404, N'编辑', 'EditPmSi', null, 2, null, 2, 'pm:si:edit', 1, 0, '', null, 2049629108299000401, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000405, N'删除', 'DeletePmSi', null, 3, null, 2, 'pm:si:del', 1, 0, '', null, 2049629108299000401, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000406, N'确认/发送', 'SendPmSi', null, 4, null, 2, 'pm:si:send', 1, 0, '', null, 2049629108299000401, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000703, N'往来单位', 'PluginPmParty', '/project/pm/parties', 5, 'fe:users', 1, null, 1, 1, '', null, 2049629108299000110, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000704, N'查询', 'QueryPmParty', null, 0, null, 2, 'pm:party:list', 1, 0, '', null, 2049629108299000703, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000705, N'新增', 'AddPmParty', null, 1, null, 2, 'pm:party:add', 1, 0, '', null, 2049629108299000703, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000706, N'编辑', 'EditPmParty', null, 2, null, 2, 'pm:party:edit', 1, 0, '', null, 2049629108299000703, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000707, N'删除', 'DeletePmParty', null, 3, null, 2, 'pm:party:del', 1, 0, '', null, 2049629108299000703, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000708, N'邮件日志', 'PluginPmMail', '/project/pm/mails', 6, 'fe:mail', 1, null, 1, 1, '', null, 2049629108299000110, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000709, N'查询', 'QueryPmMail', null, 0, null, 2, 'pm:mail:list', 1, 0, '', null, 2049629108299000708, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000710, N'测试', 'TestPmMail', null, 1, null, 2, 'pm:mail:test', 1, 0, '', null, 2049629108299000708, GETDATE(), null);
insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000502, N'报价单', 'PluginPmQuote', '/project/pm/quote-in', 3, 'fe:clipboard', 1, null, 1, 1, '', null, 2049629108299000110, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000503, N'查询', 'QueryPmQuote', null, 0, null, 2, 'pm:quote:list', 1, 0, '', null, 2049629108299000502, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000504, N'发起/上传', 'AddPmQuote', null, 1, null, 2, 'pm:quote:add', 1, 0, '', null, 2049629108299000502, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000505, N'编辑/确认', 'EditPmQuote', null, 2, null, 2, 'pm:quote:edit', 1, 0, '', null, 2049629108299000502, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000506, N'删除', 'DeletePmQuote', null, 3, null, 2, 'pm:quote:del', 1, 0, '', null, 2049629108299000502, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000507, N'导出', 'ExportPmQuote', null, 4, null, 2, 'pm:quote:export', 1, 0, '', null, 2049629108299000502, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000508, N'报出报价', 'PluginPmQuoteOut', '/project/pm/quote-out', 4, 'fe:send', 1, null, 1, 1, '', null, 2049629108299000110, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000601, N'工作量表', 'PluginPmWork', '/project/pm/work-items', 7, 'fe:list', 1, null, 1, 1, '', null, 2049629108299000110, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000602, N'查询', 'QueryPmWork', null, 0, null, 2, 'pm:work:list', 1, 0, '', null, 2049629108299000601, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000603, N'新增', 'AddPmWork', null, 1, null, 2, 'pm:work:add', 1, 0, '', null, 2049629108299000601, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000604, N'编辑', 'EditPmWork', null, 2, null, 2, 'pm:work:edit', 1, 0, '', null, 2049629108299000601, GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000605, N'删除', 'DeletePmWork', null, 3, null, 2, 'pm:work:del', 1, 0, '', null, 2049629108299000601, GETDATE(), null);
