INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'单据编号', 'PluginPmDocSeq', '/project/pm/doc-seq', 4, 'fe:hash', 1, NULL, 1, 1, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'Project' AND deleted = 0;

INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'查询', 'QueryPmDocSeq', NULL, 0, NULL, 2, 'pm:docseq:list', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmDocSeq' AND deleted = 0;

insert into pm_doc_seq (project, dc, pack, doc_type, prefix, next_val, deleted, created_time, updated_time)
values
('BKK03', 'DC1', 'MAIN', 'AUT', 'BKK03-DC1-DRT-AUT', 4, 0, GETDATE(), null),
('BKK03', 'DC1', 'MAIN', 'QIN', 'BKK03-DC1-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC1', 'MAIN', 'QTN', 'BKK03-DC1-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC1', 'FITOUT', 'AUT', 'BKK03-DC1-FITOUT-DRT-AUT', 7, 0, GETDATE(), null),
('BKK03', 'DC1', 'FITOUT', 'QIN', 'BKK03-DC1-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC1', 'FITOUT', 'QTN', 'BKK03-DC1-FITOUT-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC2', 'MAIN', 'AUT', 'BKK03-DC2-DRT-AUT', 9, 0, GETDATE(), null),
('BKK03', 'DC2', 'MAIN', 'QIN', 'BKK03-DC2-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC2', 'MAIN', 'QTN', 'BKK03-DC2-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC2', 'FITOUT', 'AUT', 'BKK03-DC2-FITOUT-DRT-AUT', 1, 0, GETDATE(), null),
('BKK03', 'DC2', 'FITOUT', 'QIN', 'BKK03-DC2-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC2', 'FITOUT', 'QTN', 'BKK03-DC2-FITOUT-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC3', 'MAIN', 'AUT', 'BKK03-DC3-DRT-AUT', 3, 0, GETDATE(), null),
('BKK03', 'DC3', 'MAIN', 'QIN', 'BKK03-DC3-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC3', 'MAIN', 'QTN', 'BKK03-DC3-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC3', 'FITOUT', 'AUT', 'BKK03-DC3-FITOUT-DRT-AUT', 2, 0, GETDATE(), null),
('BKK03', 'DC3', 'FITOUT', 'QIN', 'BKK03-DC3-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC3', 'FITOUT', 'QTN', 'BKK03-DC3-FITOUT-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC4', 'MAIN', 'AUT', 'BKK03-DC4-DRT-AUT', 3, 0, GETDATE(), null),
('BKK03', 'DC4', 'MAIN', 'QIN', 'BKK03-DC4-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC4', 'MAIN', 'QTN', 'BKK03-DC4-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC4', 'FITOUT', 'AUT', 'BKK03-DC4-FITOUT-DRT-AUT', 1, 0, GETDATE(), null),
('BKK03', 'DC4', 'FITOUT', 'QIN', 'BKK03-DC4-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC4', 'FITOUT', 'QTN', 'BKK03-DC4-FITOUT-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC5', 'MAIN', 'AUT', 'BKK03-DC5-DRT-AUT', 1, 0, GETDATE(), null),
('BKK03', 'DC5', 'MAIN', 'QIN', 'BKK03-DC5-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC5', 'MAIN', 'QTN', 'BKK03-DC5-DRT-QTN', 1, 0, GETDATE(), null),
('BKK03', 'DC5', 'FITOUT', 'AUT', 'BKK03-DC5-FITOUT-DRT-AUT', 1, 0, GETDATE(), null),
('BKK03', 'DC5', 'FITOUT', 'QIN', 'BKK03-DC5-FITOUT-DRT-QIN', 1, 0, GETDATE(), null),
('BKK03', 'DC5', 'FITOUT', 'QTN', 'BKK03-DC5-FITOUT-DRT-QTN', 1, 0, GETDATE(), null);

INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'指令单', 'PluginPmSi', '/project/pm/si', 2, 'fe:file-text', 1, NULL, 1, 1, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'Project' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'查询', 'QueryPmSi', NULL, 0, NULL, 2, 'pm:si:list', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmSi' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'发起', 'AddPmSi', NULL, 0, NULL, 2, 'pm:si:add', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmSi' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'编辑', 'EditPmSi', NULL, 0, NULL, 2, 'pm:si:edit', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmSi' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'删除', 'DeletePmSi', NULL, 0, NULL, 2, 'pm:si:del', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmSi' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'确认/发送', 'SendPmSi', NULL, 0, NULL, 2, 'pm:si:send', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmSi' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'往来单位', 'PluginPmParty', '/project/pm/parties', 5, 'fe:users', 1, NULL, 1, 1, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'Project' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'查询', 'QueryPmParty', NULL, 0, NULL, 2, 'pm:party:list', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmParty' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'新增', 'AddPmParty', NULL, 0, NULL, 2, 'pm:party:add', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmParty' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'编辑', 'EditPmParty', NULL, 0, NULL, 2, 'pm:party:edit', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmParty' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'删除', 'DeletePmParty', NULL, 0, NULL, 2, 'pm:party:del', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmParty' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'邮件日志', 'PluginPmMail', '/project/pm/mails', 6, 'fe:mail', 1, NULL, 1, 1, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'Project' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'查询', 'QueryPmMail', NULL, 0, NULL, 2, 'pm:mail:list', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmMail' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'测试', 'TestPmMail', NULL, 0, NULL, 2, 'pm:mail:test', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmMail' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'报价单', 'PluginPmQuote', '/project/pm/quote-in', 3, 'fe:clipboard', 1, NULL, 1, 1, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'Project' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'查询', 'QueryPmQuote', NULL, 0, NULL, 2, 'pm:quote:list', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmQuote' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'发起/上传', 'AddPmQuote', NULL, 1, NULL, 2, 'pm:quote:add', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmQuote' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'编辑/确认', 'EditPmQuote', NULL, 2, NULL, 2, 'pm:quote:edit', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmQuote' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'删除', 'DeletePmQuote', NULL, 3, NULL, 2, 'pm:quote:del', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmQuote' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'导出', 'ExportPmQuote', NULL, 4, NULL, 2, 'pm:quote:export', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmQuote' AND deleted = 0;

INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'报出报价', 'PluginPmQuoteOut', '/project/pm/quote-out', 4, 'fe:send', 1, NULL, 1, 1, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'Project' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'工作量表', 'PluginPmWork', '/project/pm/work-items', 7, 'fe:list', 1, NULL, 1, 1, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'Project' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'查询', 'QueryPmWork', NULL, 0, NULL, 2, 'pm:work:list', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmWork' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'新增', 'AddPmWork', NULL, 1, NULL, 2, 'pm:work:add', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmWork' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'编辑', 'EditPmWork', NULL, 2, NULL, 2, 'pm:work:edit', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmWork' AND deleted = 0;
INSERT INTO sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
SELECT N'删除', 'DeletePmWork', NULL, 3, NULL, 2, 'pm:work:del', 1, 0, '', NULL, id, GETDATE(), NULL
FROM sys_menu WHERE name = 'PluginPmWork' AND deleted = 0;
