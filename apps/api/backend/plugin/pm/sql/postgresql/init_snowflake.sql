insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000701, '单据编号', 'PluginPmDocSeq', '/project/pm/doc-seq', 4, 'fe:hash', 1, null, 1, 1, '', null, 2049629108299000110, now(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000702, '查询', 'QueryPmDocSeq', null, 0, null, 2, 'pm:docseq:list', 1, 0, '', null, 2049629108299000701, now(), null);

insert into pm_doc_seq (id, project, dc, pack, doc_type, prefix, next_val, deleted, created_time, updated_time)
values
(2049629108299000901, 'BKK03', 'DC1', 'MAIN', 'AUT', 'BKK03-DC1-DRT-AUT', 4, 0, now(), null),
(2049629108299000902, 'BKK03', 'DC1', 'MAIN', 'QIN', 'BKK03-DC1-DRT-QIN', 1, 0, now(), null),
(2049629108299000903, 'BKK03', 'DC1', 'MAIN', 'QTN', 'BKK03-DC1-DRT-QTN', 1, 0, now(), null),
(2049629108299000904, 'BKK03', 'DC1', 'FITOUT', 'AUT', 'BKK03-DC1-FITOUT-DRT-AUT', 7, 0, now(), null),
(2049629108299000905, 'BKK03', 'DC1', 'FITOUT', 'QIN', 'BKK03-DC1-FITOUT-DRT-QIN', 1, 0, now(), null),
(2049629108299000906, 'BKK03', 'DC1', 'FITOUT', 'QTN', 'BKK03-DC1-FITOUT-DRT-QTN', 1, 0, now(), null),
(2049629108299000907, 'BKK03', 'DC2', 'MAIN', 'AUT', 'BKK03-DC2-DRT-AUT', 9, 0, now(), null),
(2049629108299000908, 'BKK03', 'DC2', 'MAIN', 'QIN', 'BKK03-DC2-DRT-QIN', 1, 0, now(), null),
(2049629108299000909, 'BKK03', 'DC2', 'MAIN', 'QTN', 'BKK03-DC2-DRT-QTN', 1, 0, now(), null),
(2049629108299000910, 'BKK03', 'DC2', 'FITOUT', 'AUT', 'BKK03-DC2-FITOUT-DRT-AUT', 1, 0, now(), null),
(2049629108299000911, 'BKK03', 'DC2', 'FITOUT', 'QIN', 'BKK03-DC2-FITOUT-DRT-QIN', 1, 0, now(), null),
(2049629108299000912, 'BKK03', 'DC2', 'FITOUT', 'QTN', 'BKK03-DC2-FITOUT-DRT-QTN', 1, 0, now(), null),
(2049629108299000913, 'BKK03', 'DC3', 'MAIN', 'AUT', 'BKK03-DC3-DRT-AUT', 3, 0, now(), null),
(2049629108299000914, 'BKK03', 'DC3', 'MAIN', 'QIN', 'BKK03-DC3-DRT-QIN', 1, 0, now(), null),
(2049629108299000915, 'BKK03', 'DC3', 'MAIN', 'QTN', 'BKK03-DC3-DRT-QTN', 1, 0, now(), null),
(2049629108299000916, 'BKK03', 'DC3', 'FITOUT', 'AUT', 'BKK03-DC3-FITOUT-DRT-AUT', 2, 0, now(), null),
(2049629108299000917, 'BKK03', 'DC3', 'FITOUT', 'QIN', 'BKK03-DC3-FITOUT-DRT-QIN', 1, 0, now(), null),
(2049629108299000918, 'BKK03', 'DC3', 'FITOUT', 'QTN', 'BKK03-DC3-FITOUT-DRT-QTN', 1, 0, now(), null),
(2049629108299000919, 'BKK03', 'DC4', 'MAIN', 'AUT', 'BKK03-DC4-DRT-AUT', 3, 0, now(), null),
(2049629108299000920, 'BKK03', 'DC4', 'MAIN', 'QIN', 'BKK03-DC4-DRT-QIN', 1, 0, now(), null),
(2049629108299000921, 'BKK03', 'DC4', 'MAIN', 'QTN', 'BKK03-DC4-DRT-QTN', 1, 0, now(), null),
(2049629108299000922, 'BKK03', 'DC4', 'FITOUT', 'AUT', 'BKK03-DC4-FITOUT-DRT-AUT', 1, 0, now(), null),
(2049629108299000923, 'BKK03', 'DC4', 'FITOUT', 'QIN', 'BKK03-DC4-FITOUT-DRT-QIN', 1, 0, now(), null),
(2049629108299000924, 'BKK03', 'DC4', 'FITOUT', 'QTN', 'BKK03-DC4-FITOUT-DRT-QTN', 1, 0, now(), null),
(2049629108299000925, 'BKK03', 'DC5', 'MAIN', 'AUT', 'BKK03-DC5-DRT-AUT', 1, 0, now(), null),
(2049629108299000926, 'BKK03', 'DC5', 'MAIN', 'QIN', 'BKK03-DC5-DRT-QIN', 1, 0, now(), null),
(2049629108299000927, 'BKK03', 'DC5', 'MAIN', 'QTN', 'BKK03-DC5-DRT-QTN', 1, 0, now(), null),
(2049629108299000928, 'BKK03', 'DC5', 'FITOUT', 'AUT', 'BKK03-DC5-FITOUT-DRT-AUT', 1, 0, now(), null),
(2049629108299000929, 'BKK03', 'DC5', 'FITOUT', 'QIN', 'BKK03-DC5-FITOUT-DRT-QIN', 1, 0, now(), null),
(2049629108299000930, 'BKK03', 'DC5', 'FITOUT', 'QTN', 'BKK03-DC5-FITOUT-DRT-QTN', 1, 0, now(), null);
