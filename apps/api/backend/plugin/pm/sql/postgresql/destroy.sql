delete from sys_menu where name in ('QueryPmDocSeq');
delete from sys_menu where name = 'PluginPmDocSeq';
drop table if exists pm_doc_seq;
select setval(pg_get_serial_sequence('sys_menu', 'id'), coalesce(max(id), 0) + 1, true) from sys_menu;
