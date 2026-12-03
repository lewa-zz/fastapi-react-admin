delete from sys_menu where name in ('QueryWir', 'AddWir', 'EditWir', 'DeleteWir', 'AddWirType', 'EditWirType', 'DeleteWirType', 'ImportWir', 'ExportWirRecord');
delete from sys_menu where name = 'PluginWir';
DELETE FROM sys_menu WHERE name = 'Project';
drop table if exists wir_record;
drop table if exists wir_type;
select setval(pg_get_serial_sequence('sys_menu', 'id'), coalesce(max(id), 0) + 1, true) from sys_menu;

delete from sys_role_menu where menu_id = 2049629108299000112;
delete from sys_menu where name = 'StartWirFlow';
delete from sys_role where code in ('PMXWIR_001', 'CB');
