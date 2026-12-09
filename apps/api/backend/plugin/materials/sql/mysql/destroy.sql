delete from sys_menu where name in ('QueryPmMaterial', 'AddPmMaterial', 'EditPmMaterial', 'DeletePmMaterial', 'ImportPmMaterial', 'ExportPmMaterial', 'ViewPmMaterialPrice');
delete from sys_menu where name = 'PluginPmMaterial';
drop table if exists pm_price_history;
drop table if exists pm_material;
