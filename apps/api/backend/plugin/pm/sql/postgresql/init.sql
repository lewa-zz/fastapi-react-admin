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
