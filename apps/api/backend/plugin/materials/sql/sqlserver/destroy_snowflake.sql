DELETE FROM sys_menu WHERE name IN ('QueryPmMaterial', 'AddPmMaterial', 'EditPmMaterial', 'DeletePmMaterial', 'ImportPmMaterial', 'ExportPmMaterial', 'ViewPmMaterialPrice');
DELETE FROM sys_menu WHERE name = 'PluginPmMaterial';
DROP TABLE IF EXISTS pm_price_history;
DROP TABLE IF EXISTS pm_material;
