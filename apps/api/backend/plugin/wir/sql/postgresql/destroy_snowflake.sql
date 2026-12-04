delete from sys_menu where name in ('QueryWir', 'AddWir', 'EditWir', 'DeleteWir', 'AddWirType', 'EditWirType', 'DeleteWirType', 'ImportWir', 'ExportWirRecord');
delete from sys_menu where name = 'PluginWir';
DELETE FROM sys_menu WHERE name = 'Project';
drop table if exists wir_record;
drop table if exists wir_type;

delete from sys_role_menu where menu_id = 2049629108299000112;
delete from sys_menu where name = 'StartWirFlow';
delete from sys_role where code in ('PMXWIR_001', 'CB');

delete from wf_definition_version where definition_id in (select id from wf_definition where code = 'WIR');

delete from wf_definition where code = 'WIR';
