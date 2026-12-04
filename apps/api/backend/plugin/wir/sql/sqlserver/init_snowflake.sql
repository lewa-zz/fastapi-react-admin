INSERT INTO sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
VALUES (2049629108299000110, N'项目管理', 'Project', '/project', 2, 'fe:folder', 0, NULL, 1, 1, '', NULL, NULL, GETDATE(), NULL);

INSERT INTO sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
VALUES (2049629108299000101, N'WIR 台账', 'PluginWir', '/project/wir', 1, 'fe:book-open', 1, NULL, 1, 1, '', NULL, 2049629108299000110, GETDATE(), NULL);

INSERT INTO sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
VALUES
(2049629108299000102, N'查询', 'QueryWir', NULL, 0, NULL, 2, 'wir:record:list', 1, 0, '', NULL, 2049629108299000101, GETDATE(), NULL),
(2049629108299000103, N'新增', 'AddWir', NULL, 1, NULL, 2, 'wir:record:add', 1, 0, '', NULL, 2049629108299000101, GETDATE(), NULL),
(2049629108299000104, N'修改', 'EditWir', NULL, 2, NULL, 2, 'wir:record:edit', 1, 0, '', NULL, 2049629108299000101, GETDATE(), NULL),
(2049629108299000105, N'删除', 'DeleteWir', NULL, 3, NULL, 2, 'wir:record:del', 1, 0, '', NULL, 2049629108299000101, GETDATE(), NULL),
(2049629108299000106, N'新增类型', 'AddWirType', NULL, 4, NULL, 2, 'wir:type:add', 1, 0, '', NULL, 2049629108299000101, GETDATE(), NULL),
(2049629108299000107, N'修改类型', 'EditWirType', NULL, 5, NULL, 2, 'wir:type:edit', 1, 0, '', NULL, 2049629108299000101, GETDATE(), NULL),
(2049629108299000108, N'删除类型', 'DeleteWirType', NULL, 6, NULL, 2, 'wir:type:del', 1, 0, '', NULL, 2049629108299000101, GETDATE(), NULL),
(2049629108299000109, N'导入', 'ImportWir', null, 7, null, 2, 'wir:import', 1, 0, '', null, 2049629108299000101, GETDATE(), null),
(2049629108299000111, N'导出', 'ExportWirRecord', null, 8, null, 2, 'wir:export', 1, 0, '', null, 2049629108299000101, GETDATE(), null);

insert into sys_role (id, code, name, status, is_filter_scopes, remark, created_time, updated_time)
values
(3000000000000000014, 'PMXWIR_001', 'WIR 审核', 1, true, 'WIR 业务流程的 PMX 审核角色', GETDATE(), null),
(3000000000000000015, 'CB', 'CB 审核', 1, true, 'WIR 业务流程的 CB 审核角色', GETDATE(), null);

insert into sys_menu (id, title, name, path, sort, icon, type, perms, status, display, link, remark, parent_id, created_time, updated_time)
values (2049629108299000112, '发起流程', 'StartWirFlow', null, 9, null, 2, 'wir:record:start', 1, 0, '', null, 2049629108299000101, GETDATE(), null);

insert into sys_role_menu (id, role_id, menu_id)
values
(3000000000000000099, 2048601269345583104, 2049629108299000112),
(3000000000000000100, 3000000000000000014, 2049629108299000112);

insert into sys_role_menu (id, role_id, menu_id)
values
(3000000000000000101, 2048601269345583104, 2049629108299000102),
(3000000000000000102, 3000000000000000014, 2049629108299000102),
(3000000000000000103, 2048601269345583104, 2049629108299000103),
(3000000000000000104, 3000000000000000014, 2049629108299000103),
(3000000000000000105, 2048601269345583104, 2049629108299000104),
(3000000000000000106, 3000000000000000014, 2049629108299000104),
(3000000000000000107, 2048601269345583104, 2049629108299000105),
(3000000000000000108, 3000000000000000014, 2049629108299000105),
(3000000000000000109, 2048601269345583104, 2049629108299000106),
(3000000000000000110, 3000000000000000014, 2049629108299000106),
(3000000000000000111, 2048601269345583104, 2049629108299000107),
(3000000000000000112, 3000000000000000014, 2049629108299000107),
(3000000000000000113, 2048601269345583104, 2049629108299000108),
(3000000000000000114, 3000000000000000014, 2049629108299000108),
(3000000000000000115, 2048601269345583104, 2049629108299000109),
(3000000000000000116, 3000000000000000014, 2049629108299000109),
(3000000000000000117, 2048601269345583104, 2049629108299000111),
(3000000000000000118, 3000000000000000014, 2049629108299000111);

insert into sys_role_menu (id, role_id, menu_id)
values
(3000000000000000119, 3000000000000000014, 2049629108253622302),
(3000000000000000120, 3000000000000000015, 2049629108253622302);

INSERT INTO wf_definition (id, code, name, biz_type, category, icon, description, status, draft_form_json, draft_model_json, current_version_id, sort, created_time, updated_time, deleted, deleted_time)
VALUES (3000000000000000103, 'WIR', N'WIR 业务流程', 'wir_record', N'项目管理', 'mdi:clipboard-check-outline', N'WIR 台账审批：发起（待审核 PDF）→ PMX 审核（PMWeb 编号）→ CB 审核（TML 编号 + 批复状态）', 'published', N'{"schemaVersion": 1, "fields": [{"id": "f_doc_pdf", "type": "attachment", "label": "待审核 PDF", "required": true}, {"id": "f_pmweb_no", "type": "text", "label": "PMWeb 编号", "required": true, "placeholder": "PMX 审核时填写"}, {"id": "f_pmx_pdf", "type": "attachment", "label": "修改后的 PDF", "required": true, "placeholder": "PMX 审核时上传"}, {"id": "f_tml_no", "type": "text", "label": "TML 编号", "required": true, "placeholder": "CB 审核时填写"}, {"id": "f_cb_pdf", "type": "attachment", "label": "签名后的 PDF", "required": true, "placeholder": "CB 审核时上传"}, {"id": "f_doc_status", "type": "select", "label": "批复状态", "required": true, "options": [{"label": "批准", "value": "approved"}, {"label": "批准（带意见）", "value": "approved as noted"}]}]}', N'{"schemaVersion": 1, "root": {"type": "start", "id": "start", "fieldPerms": {"f_doc_pdf": "editable", "f_pmweb_no": "hidden", "f_pmx_pdf": "readonly", "f_tml_no": "hidden", "f_cb_pdf": "readonly", "f_doc_status": "hidden"}, "next": {"type": "approval", "id": "n_pmx", "name": "PMX 审核", "mode": "any", "assignee": {"kind": "role", "role_ids": ["3000000000000000014"], "scope": "none"}, "onEmpty": "admin", "actions": null, "fieldPerms": {"f_doc_pdf": "readonly", "f_pmweb_no": "editable", "f_pmx_pdf": "editable", "f_tml_no": "hidden", "f_cb_pdf": "readonly", "f_doc_status": "hidden"}, "next": {"type": "approval", "id": "n_cb", "name": "CB 审核", "mode": "any", "assignee": {"kind": "role", "role_ids": ["3000000000000000015"], "scope": "none"}, "onEmpty": "admin", "actions": null, "fieldPerms": {"f_doc_pdf": "readonly", "f_pmweb_no": "readonly", "f_pmx_pdf": "readonly", "f_tml_no": "editable", "f_cb_pdf": "editable", "f_doc_status": "editable"}, "next": null}}}}', 3000000000000000104, 0, GETDATE(), NULL, 0, NULL);

INSERT INTO wf_definition_version (id, definition_id, version_no, form_json, model_json, published_by, created_time, updated_time)
VALUES (3000000000000000104, 3000000000000000103, 1, N'{"schemaVersion": 1, "fields": [{"id": "f_doc_pdf", "type": "attachment", "label": "待审核 PDF", "required": true}, {"id": "f_pmweb_no", "type": "text", "label": "PMWeb 编号", "required": true, "placeholder": "PMX 审核时填写"}, {"id": "f_pmx_pdf", "type": "attachment", "label": "修改后的 PDF", "required": true, "placeholder": "PMX 审核时上传"}, {"id": "f_tml_no", "type": "text", "label": "TML 编号", "required": true, "placeholder": "CB 审核时填写"}, {"id": "f_cb_pdf", "type": "attachment", "label": "签名后的 PDF", "required": true, "placeholder": "CB 审核时上传"}, {"id": "f_doc_status", "type": "select", "label": "批复状态", "required": true, "options": [{"label": "批准", "value": "approved"}, {"label": "批准（带意见）", "value": "approved as noted"}]}]}', N'{"schemaVersion": 1, "root": {"type": "start", "id": "start", "fieldPerms": {"f_doc_pdf": "editable", "f_pmweb_no": "hidden", "f_pmx_pdf": "readonly", "f_tml_no": "hidden", "f_cb_pdf": "readonly", "f_doc_status": "hidden"}, "next": {"type": "approval", "id": "n_pmx", "name": "PMX 审核", "mode": "any", "assignee": {"kind": "role", "role_ids": ["3000000000000000014"], "scope": "none"}, "onEmpty": "admin", "actions": null, "fieldPerms": {"f_doc_pdf": "readonly", "f_pmweb_no": "editable", "f_pmx_pdf": "editable", "f_tml_no": "hidden", "f_cb_pdf": "readonly", "f_doc_status": "hidden"}, "next": {"type": "approval", "id": "n_cb", "name": "CB 审核", "mode": "any", "assignee": {"kind": "role", "role_ids": ["3000000000000000015"], "scope": "none"}, "onEmpty": "admin", "actions": null, "fieldPerms": {"f_doc_pdf": "readonly", "f_pmweb_no": "readonly", "f_pmx_pdf": "readonly", "f_tml_no": "editable", "f_cb_pdf": "editable", "f_doc_status": "editable"}, "next": null}}}}', 2048601263834267648, GETDATE(), NULL);
