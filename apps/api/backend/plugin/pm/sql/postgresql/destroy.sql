delete from sys_menu where name in ('QueryPmDocSeq');
delete from sys_menu where name = 'PluginPmDocSeq';
drop table if exists pm_doc_seq;
select setval(pg_get_serial_sequence('sys_menu', 'id'), coalesce(max(id), 0) + 1, true) from sys_menu;

delete from sys_menu where name in ('QueryPmSi', 'AddPmSi', 'EditPmSi', 'DeletePmSi', 'SendPmSi');
delete from sys_menu where name = 'PluginPmSi';
delete from sys_menu where name in ('QueryPmParty', 'AddPmParty', 'EditPmParty', 'DeletePmParty');
delete from sys_menu where name = 'PluginPmParty';
delete from sys_menu where name in ('QueryPmMail', 'TestPmMail');
delete from sys_menu where name = 'PluginPmMail';
drop table if exists pm_mail_log;
drop table if exists pm_party;
drop table if exists pm_si_file;
drop table if exists pm_si;
delete from sys_menu where name in ('QueryPmQuote', 'AddPmQuote', 'EditPmQuote', 'DeletePmQuote', 'ExportPmQuote');
delete from sys_menu where name = 'PluginPmQuote';
drop table if exists pm_quote_item;
drop table if exists pm_work_item;
drop table if exists pm_quote_file;
drop table if exists pm_quote;

delete from sys_menu where name in ('QueryPmWork', 'AddPmWork', 'EditPmWork', 'DeletePmWork');
delete from sys_menu where name = 'PluginPmWork';
delete from sys_menu where name = 'PluginPmQuoteOut';
