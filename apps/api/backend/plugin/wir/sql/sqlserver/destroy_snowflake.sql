DELETE FROM sys_menu WHERE name IN ('QueryWir', 'AddWir', 'EditWir', 'DeleteWir', 'AddWirType', 'EditWirType', 'DeleteWirType', 'ImportWir', 'ExportWirRecord');
DELETE FROM sys_menu WHERE name = 'PluginWir';
DELETE FROM sys_menu WHERE name = 'Project';
DROP TABLE IF EXISTS wir_record;
DROP TABLE IF EXISTS wir_type;

DELETE FROM sys_role_menu where menu_id = 2049629108299000112;
DELETE FROM sys_menu where name = 'StartWirFlow';
DELETE FROM sys_role where code in ('PMXWIR_001', 'CB');

DELETE FROM wf_definition_version WHERE definition_id IN (SELECT id FROM wf_definition WHERE code = 'WIR');

DELETE FROM wf_definition WHERE code = 'WIR';
