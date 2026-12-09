delete from sys_menu where name in ('QueryPmDocSeq');
delete from sys_menu where name = 'PluginPmDocSeq';
drop table if exists pm_doc_seq;
