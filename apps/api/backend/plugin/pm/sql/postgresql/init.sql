do $$
declare
    project_menu_id bigint;
    pm_doc_seq_menu_id bigint;
begin
    select id into project_menu_id from sys_menu where name = 'Project' and deleted = 0 limit 1;

    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('单据编号', 'PluginPmDocSeq', '/project/pm/doc-seq', 4, 'fe:hash', 1, null, 1, 1, '', null, project_menu_id, now(), null)
    returning id into pm_doc_seq_menu_id;

    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('查询', 'QueryPmDocSeq', null, 0, null, 2, 'pm:docseq:list', 1, 0, '', null, pm_doc_seq_menu_id, now(), null);
end $$;

select setval(pg_get_serial_sequence('sys_menu', 'id'), coalesce(max(id), 0) + 1, true) from sys_menu;

insert into pm_doc_seq (project, dc, pack, doc_type, prefix, next_val, deleted, created_time, updated_time)
values
('BKK03', 'DC1', 'MAIN', 'AUT', 'BKK03-DC1-DRT-AUT', 4, 0, now(), null),
('BKK03', 'DC1', 'MAIN', 'QIN', 'BKK03-DC1-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC1', 'MAIN', 'QTN', 'BKK03-DC1-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC1', 'FITOUT', 'AUT', 'BKK03-DC1-FITOUT-DRT-AUT', 7, 0, now(), null),
('BKK03', 'DC1', 'FITOUT', 'QIN', 'BKK03-DC1-FITOUT-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC1', 'FITOUT', 'QTN', 'BKK03-DC1-FITOUT-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC2', 'MAIN', 'AUT', 'BKK03-DC2-DRT-AUT', 9, 0, now(), null),
('BKK03', 'DC2', 'MAIN', 'QIN', 'BKK03-DC2-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC2', 'MAIN', 'QTN', 'BKK03-DC2-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC2', 'FITOUT', 'AUT', 'BKK03-DC2-FITOUT-DRT-AUT', 1, 0, now(), null),
('BKK03', 'DC2', 'FITOUT', 'QIN', 'BKK03-DC2-FITOUT-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC2', 'FITOUT', 'QTN', 'BKK03-DC2-FITOUT-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC3', 'MAIN', 'AUT', 'BKK03-DC3-DRT-AUT', 3, 0, now(), null),
('BKK03', 'DC3', 'MAIN', 'QIN', 'BKK03-DC3-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC3', 'MAIN', 'QTN', 'BKK03-DC3-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC3', 'FITOUT', 'AUT', 'BKK03-DC3-FITOUT-DRT-AUT', 2, 0, now(), null),
('BKK03', 'DC3', 'FITOUT', 'QIN', 'BKK03-DC3-FITOUT-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC3', 'FITOUT', 'QTN', 'BKK03-DC3-FITOUT-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC4', 'MAIN', 'AUT', 'BKK03-DC4-DRT-AUT', 3, 0, now(), null),
('BKK03', 'DC4', 'MAIN', 'QIN', 'BKK03-DC4-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC4', 'MAIN', 'QTN', 'BKK03-DC4-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC4', 'FITOUT', 'AUT', 'BKK03-DC4-FITOUT-DRT-AUT', 1, 0, now(), null),
('BKK03', 'DC4', 'FITOUT', 'QIN', 'BKK03-DC4-FITOUT-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC4', 'FITOUT', 'QTN', 'BKK03-DC4-FITOUT-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC5', 'MAIN', 'AUT', 'BKK03-DC5-DRT-AUT', 1, 0, now(), null),
('BKK03', 'DC5', 'MAIN', 'QIN', 'BKK03-DC5-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC5', 'MAIN', 'QTN', 'BKK03-DC5-DRT-QTN', 1, 0, now(), null),
('BKK03', 'DC5', 'FITOUT', 'AUT', 'BKK03-DC5-FITOUT-DRT-AUT', 1, 0, now(), null),
('BKK03', 'DC5', 'FITOUT', 'QIN', 'BKK03-DC5-FITOUT-DRT-QIN', 1, 0, now(), null),
('BKK03', 'DC5', 'FITOUT', 'QTN', 'BKK03-DC5-FITOUT-DRT-QTN', 1, 0, now(), null);

do $$
declare
    project_menu_id bigint;
    si_menu_id bigint;
    party_menu_id bigint;
    mail_menu_id bigint;
begin
    select id into project_menu_id from sys_menu where name = 'Project' and deleted = 0 limit 1;

    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('指令单', 'PluginPmSi', '/project/pm/si', 2, 'fe:file-text', 1, null, 1, 1, '', null, project_menu_id, now(), null)
    returning id into si_menu_id;
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('查询', 'QueryPmSi', null, 0, null, 2, 'pm:si:list', 1, 0, '', null, si_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('发起', 'AddPmSi', null, 0, null, 2, 'pm:si:add', 1, 0, '', null, si_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('编辑', 'EditPmSi', null, 0, null, 2, 'pm:si:edit', 1, 0, '', null, si_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('删除', 'DeletePmSi', null, 0, null, 2, 'pm:si:del', 1, 0, '', null, si_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('确认/发送', 'SendPmSi', null, 0, null, 2, 'pm:si:send', 1, 0, '', null, si_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('往来单位', 'PluginPmParty', '/project/pm/parties', 5, 'fe:users', 1, null, 1, 1, '', null, project_menu_id, now(), null)
    returning id into party_menu_id;
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('查询', 'QueryPmParty', null, 0, null, 2, 'pm:party:list', 1, 0, '', null, party_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('新增', 'AddPmParty', null, 0, null, 2, 'pm:party:add', 1, 0, '', null, party_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('编辑', 'EditPmParty', null, 0, null, 2, 'pm:party:edit', 1, 0, '', null, party_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('删除', 'DeletePmParty', null, 0, null, 2, 'pm:party:del', 1, 0, '', null, party_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('邮件日志', 'PluginPmMail', '/project/pm/mails', 6, 'fe:mail', 1, null, 1, 1, '', null, project_menu_id, now(), null)
    returning id into mail_menu_id;
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('查询', 'QueryPmMail', null, 0, null, 2, 'pm:mail:list', 1, 0, '', null, mail_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('测试', 'TestPmMail', null, 0, null, 2, 'pm:mail:test', 1, 0, '', null, mail_menu_id, now(), null);
end $$;

select setval(pg_get_serial_sequence('sys_menu', 'id'), coalesce(max(id), 0) + 1, true) from sys_menu;
do $$
declare
    project_menu_id bigint;
    quote_menu_id bigint;
begin
    select id into project_menu_id from sys_menu where name = 'Project' and deleted = 0 limit 1;
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('报价单', 'PluginPmQuote', '/project/pm/quote-in', 3, 'fe:clipboard', 1, null, 1, 1, '', null, project_menu_id, now(), null)
    returning id into quote_menu_id;
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('查询', 'QueryPmQuote', null, 0, null, 2, 'pm:quote:list', 1, 0, '', null, quote_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('发起/上传', 'AddPmQuote', null, 1, null, 2, 'pm:quote:add', 1, 0, '', null, quote_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('编辑/确认', 'EditPmQuote', null, 2, null, 2, 'pm:quote:edit', 1, 0, '', null, quote_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('删除', 'DeletePmQuote', null, 3, null, 2, 'pm:quote:del', 1, 0, '', null, quote_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('导出', 'ExportPmQuote', null, 4, null, 2, 'pm:quote:export', 1, 0, '', null, quote_menu_id, now(), null);
end $$;

select setval(pg_get_serial_sequence('sys_menu', 'id'), coalesce(max(id), 0) + 1, true) from sys_menu;

do $$
declare
    project_menu_id bigint;
    work_menu_id bigint;
begin
    select id into project_menu_id from sys_menu where name = 'Project' and deleted = 0 limit 1;

    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('报出报价', 'PluginPmQuoteOut', '/project/pm/quote-out', 4, 'fe:send', 1, null, 1, 1, '', null, project_menu_id, now(), null);

    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('工作量表', 'PluginPmWork', '/project/pm/work-items', 7, 'fe:list', 1, null, 1, 1, '', null, project_menu_id, now(), null)
    returning id into work_menu_id;

    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('查询', 'QueryPmWork', null, 0, null, 2, 'pm:work:list', 1, 0, '', null, work_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('新增', 'AddPmWork', null, 1, null, 2, 'pm:work:add', 1, 0, '', null, work_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('编辑', 'EditPmWork', null, 2, null, 2, 'pm:work:edit', 1, 0, '', null, work_menu_id, now(), null);
    insert into sys_menu (title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
    values ('删除', 'DeletePmWork', null, 3, null, 2, 'pm:work:del', 1, 0, '', null, work_menu_id, now(), null);
end $$;

select setval(pg_get_serial_sequence('sys_menu', 'id'), coalesce(max(id), 0) + 1, true) from sys_menu;
