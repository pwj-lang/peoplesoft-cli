"""Field/Record writes retain the version of the downloaded editing baseline."""
import hashlib
import json
import re
import time
from pathlib import Path
import edit_snapshots as snapshots
from sql_editor import expected_text
from definition_types import OBJECT_TYPES

ENDPOINTS = {"field": "AI_OPER_FIELD_DEFN.v1/", "record": "AI_OPER_RECORD_DEFN.v1/"}
APP_PACKAGE_ENDPOINT = "AI_OPER_APP_PKG_POST.v1/"
ALTER_VALUES_PACKAGE = "C_META_DATA_PKG"
ALTER_VALUES_CLASS = "C_META_DATA_PKG:MetaData:Write:OperRecordDefn"
RECORD_OPS = {"create": "createRecord", "modify": "modifyRecord", "modify-code": "modifyPeopleCode",
              "modify-sql": "modifySQL", "delete-code": "deletePeopleCode", "delete": "deleteRecord",
              "delete-field": "deleteRecordField", "build": "buildRecord", "alter": "buildRecord", "create-view": "buildRecord"}


def _require_alter_values_capability(api):
    """Fail closed for explicit Alter values unless the deployed handler consumes them."""
    import server_capabilities as capabilities
    try:
        report = capabilities.fetch(api)
        if report is not None:
            capabilities.require(api, report, "record", "alterValues")
            return
    except api.PSAPIError as exc:
        raise api.PSAPIError(
            f"未发送 Alter 请求、未执行 DDL。{exc.detail}", code=exc.code, hint=exc.hint
        ) from exc
    _require_legacy_alter_values(api)


def _require_legacy_alter_values(api):
    """Only the older list service's explicit unsupported-kind response reaches here."""
    try:
        source = api._api_call(APP_PACKAGE_ENDPOINT, {
            "packageRoot": ALTER_VALUES_PACKAGE,
            "classPath": ALTER_VALUES_CLASS,
            "operationType": "viewPeopleCode",
        })
    except Exception as exc:
        raise api.PSAPIError(
            "Alter 回填安全校验失败：无法读取 OperRecordDefn 服务类；未发送 Alter 请求、未执行 DDL。"
            "请确认当前账号可读取该类，且目标环境已部署支持 alterValues 的服务端补丁。"
        ) from exc

    code = source.get("peoplecode") if isinstance(source, dict) else None
    normalized = re.sub(r"\s+", "", code).casefold() if isinstance(code, str) else ""
    required = (
        '&p_req.isexist("altervalues")',
        '&p_req.getjsonarray("altervalues")',
        "&defaulttext=&overridevalues[&overrideindex]",
        "&bindvalues.push(&defaulttext)",
        "createsql(&sql,&bindvalues)",
        "altervaluesmayonlyspecifyfieldsnewlyaddedtothephysicaltable:",
        "&out=%this.alterrecordcli(&_recname,&req)",
    )
    # The method signature has a variable return type across source formatting, so
    # check the stable argument prefix separately and require the implementation markers.
    signature = re.search(
        r"method\s+AlterRecordCli\s*\(\s*&p_RecName\s+as\s+String\s*,\s*&p_req\s+as\s+C_JSON_API:JSONObject\s*\)",
        code if isinstance(code, str) else "", re.IGNORECASE,
    )
    if (not isinstance(source, dict) or source.get("programExists") is not True or not signature
            or any(marker not in normalized for marker in required)):
        raise api.PSAPIError(
            "Alter 回填安全校验失败：当前 OperRecordDefn 未声明并实现 alterValues 回填合约；"
            "未发送 Alter 请求、未执行 DDL。请确认已部署支持 alterValues 的服务端补丁。"
        )


def _context(api, kind, name):
    return dict(environment=api.ENVIRONMENT, baseUrl=api.BASE_URL, node=api.NODE,
                username=api.USERNAME, definitionKind=kind, definitionName=name)


def _key_path(api, kind, name):
    key = hashlib.sha256(json.dumps(_context(api, kind, name), sort_keys=True).encode()).hexdigest()[:16]
    return (api._artifact_dir() / f"{kind}_{key}_{name}.structure.json").resolve()


def _path(api, kind, name):
    return snapshots.resolve(api, _key_path(api, kind, name))


def _save(api, kind, name, data, path=None, artifact="structure", *, indexed=False, **keys):
    body = dict(data, **_context(api, kind, name), artifactKind=artifact, **keys)
    return snapshots.capture(api, path or _key_path(api, kind, name), body,
                             fixed=path is not None and not indexed)


def _read(api, kind, name, **extra):
    return api._api_call(ENDPOINTS[kind], dict(operationType="struct",
        **{"fieldName" if kind == "field" else "recordName": name}, **extra))


def header_patch(api, args):
    """AE and root package headers both accept a sparse pair of text fields."""
    patch = {k: getattr(args, k) for k in ('descr', 'comment') if getattr(args, k, None) is not None}
    if not patch or any(not isinstance(v, str) for v in patch.values()) or len(patch.get('descr', '')) > 30:
        raise api.PSAPIError('请提供 --descr 或 --comment，描述最长 30 字符。')
    return patch


def verify_header(api, before, fresh, patch, result, dry, *, ae):
    """Compare against the current login's pre-read, using the original native version."""
    key = 'aeId' if ae else 'packageRoot'
    name = before.get(key)
    if not name or not isinstance(result, dict) or not isinstance(fresh, dict):
        raise api.PSAPIError('缺少程序头或根包的完整回读。')
    original = native_version(api, before)
    version = native_version(api, fresh)
    if (original is None or version is None or result.get('dryRun') is not dry
            or result.get('beforeVersion') != original or result.get('version') != version
            or (version == original) != dry or not isinstance(result.get('language'), str)
            or not result['language'].strip() or result.get(key) != name or fresh.get(key) != name):
        raise api.PSAPIError('程序头或根包的名称、语言、预演状态或版本不符。')
    for attr in ('descr', 'comment'):
        if not isinstance(before.get(attr), str):
            raise api.PSAPIError(f'原始读取缺少 {attr} 文本。')
        expected = patch.get(attr, before[attr])
        if result.get(attr) != expected or fresh.get(attr) != (before[attr] if dry else expected):
            raise api.PSAPIError(f'{attr} 与当前语言预期文本不符。')
    if ae:
        scope = ('program', 'sections', 'stateRecords', 'tempTables')
        same = all(k in before and k in fresh and before[k] == fresh[k] for k in scope)
        expected_key = (33, (66, name), (0, ''), (0, ''), (0, ''))
    else:
        tree, previous = fresh.get('packageTree'), before.get('packageTree')
        same = (isinstance(tree, dict) and isinstance(previous, dict)
                and tree.get('classPath') == name and tree.get('packageVersion') == version
                and 'children' in tree and 'children' in previous and tree['children'] == previous['children'])
        expected_key = (57, (104, name), (116, name), (117, '.'), (0, ''))
    if not same or (dry and before != fresh):
        raise api.PSAPIError('头部修改影响了子定义，或预演改变了原定义。')
    items = result.get('projectItems')
    if (not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict)
            or any(not isinstance(items[0].get(f'objectValue{i}'), str) for i in range(1, 5))
            or items[0].get('deleted') is not False or api._project_item_key(items[0]) != expected_key):
        raise api.PSAPIError('响应缺少唯一正确的原生 Copy 键。')


def native_version(api, data, exists_field='exists'):
    version = data.get('version')
    if data.get(exists_field) is True and type(version) is int and version >= 0:
        return version
    if data.get(exists_field) is False and 'version' not in data:
        return None
    raise api.PSAPIError(f'数据库版本与 {exists_field} 不符，请核对读写端部署与原始快照。')


def snapshot_version(api, data, marker, prefix, legacy_unmarked=False):
    control = data.get(marker)
    if type(control) is int and control == 2:
        return native_version(api, data, 'versionExists')
    version = data.get('version')
    if ((type(control) is int and control == 1) or (control is None and legacy_unmarked)):
        if isinstance(version, str) and version.startswith(prefix):
            return version
    raise api.PSAPIError(f'快照缺少有效的 {marker} 和数据库版本，请保留改稿并核对部署及原始快照。')


def editor_index(api, kind, name, **keys):
    identity = dict(_context(api, kind, name), **keys)
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:20]
    return api._artifact_dir() / f'{kind}_{key}_code.snapshot.json'


def _snapshot(api, args, kind, name):
    supplied = getattr(args, "snapshot", None)
    draft = getattr(args, "file", None) if args.op in ("create", "modify", "merge", "diff", "alter", "modify-code", "modify-sql") else None
    if draft and str(draft).lstrip().startswith(("{", "[")):
        draft = None
    if supplied:
        path = Path(supplied).resolve()
    elif args.op == "delete-code":
        path = snapshots.resolve(api, editor_index(api, kind, name, fieldName=args.fieldname, event=args.event))
        if not path.is_file():
            path = _path(api, kind, name)
    elif draft and (args.op in ("modify-code", "modify-sql", "merge") or snapshots.sidecar(draft).is_file()):
        path = snapshots.sidecar(draft)
    else:
        path = _path(api, kind, name)
    if not path.is_file():
        raise api.PSAPIError(f"缺少版本快照：先读取 {kind} struct/view-code/view-sql，使用下载的文件或 --snapshot。")
    try:
        data = snapshots.read(api, path, draft)
    except (OSError, ValueError) as exc:
        raise api.PSAPIError(f"无法读取版本快照：{path}") from exc
    if not isinstance(data, dict) or any(data.get(k) != v for k, v in _context(api, kind, name).items()):
        raise api.PSAPIError("版本快照的环境、服务器、账号、对象类型或名称不符。")
    prefix = "f1:" if kind == "field" else "r1:"
    snapshot_version(api, data, kind + 'VersionControl', prefix, legacy_unmarked=True)
    if args.op == "modify-code" or (args.op == "delete-code" and (data.get("recordVersionControl") == 2 or data.get("artifactKind") == "code")):
        if data.get("artifactKind") != "code" or data.get("fieldName") != args.fieldname or data.get("event") != args.event:
            raise api.PSAPIError("代码修改必须使用该 Record/Field/Event 的 view-code 快照。")
    elif args.op == "modify-sql":
        if data.get("artifactKind") != "sql" or not isinstance(data.get("statement"), dict):
            raise api.PSAPIError("SQL 修改必须使用该 Record 的 view-sql 快照。")
    elif data.get("artifactKind") != "structure":
        raise api.PSAPIError("定义操作必须使用 struct 的结构快照。")
    return data


def _save_text(api, kind, name, data, artifact, text, prefix="", **keys):
    identity = dict(_context(api, kind, name), artifactKind=artifact, **keys)
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]
    file = api._cache_artifact(prefix + key + "_" + name + ("_" + keys.get("fieldName", "") if artifact == "code" else ""),
                               ".pcode" if artifact == "code" else ".sql", text)
    sidecar = _save(api, kind, name, data, Path(str(file) + ".snapshot.json"), artifact, **keys)
    return file, sidecar


def _conflict(api, args, kind, name, error, before=None, patch=None, text=None):
    prefix = f"conflict_{time.time_ns()}_"
    paths = []
    try:
        latest = _read(api, kind, name)
        paths.append(str(_save(api, kind, name, latest, api._artifact_dir() / f"{prefix}{name}.structure.json")))
        if args.op == "modify" and before is not None and patch is not None:
            from edit_merge import prepare
            report = prepare(api, kind, name, before, patch, latest, paths[0])
            paths.append("三方比较：" + report["reportPath"])
            if report.get("mergedPath"):
                paths.append("待审核合并稿：" + report["mergedPath"])
            elif report["conflicts"]:
                paths.append("需人工处理：" + ", ".join(report["conflicts"]))
        if kind == "record" and args.op in ("modify-code", "delete-code") and latest.get("exists"):
            data = api._api_call(ENDPOINTS[kind], dict(recordName=name, fieldName=args.fieldname,
                event=args.event, operationType="viewPeopleCode"))
            paths.extend(map(str, _save_text(api, kind, name, data, "code", data.get("peoplecode") or "",
                prefix, fieldName=args.fieldname, event=args.event)))
            if args.op == "modify-code":
                from edit_merge import compare_text
                paths.append(compare_text(api, before.get("peoplecode"), text, data.get("peoplecode")))
        if kind == "record" and args.op == "modify-sql" and latest.get("exists"):
            data = api._api_call(ENDPOINTS[kind], dict(recordName=name, operationType="viewSQL"))
            for stmt in data.get("statements", []):
                paths.extend(map(str, _save_text(api, kind, name, data, "sql", stmt.get("sqlText") or "", prefix, statement=stmt)))
                if all(stmt.get(k) == before["statement"].get(k) for k in ("market", "dbType", "effdt")):
                    from edit_merge import compare_text
                    paths.append(compare_text(api, before["statement"].get("sqlText"), text, stmt.get("sqlText")))
    except Exception as exc:  # Preserve the original 409 even if the follow-up read fails.
        paths.append("最新状态读取或差异生成失败：" + type(exc).__name__)
    raise api.PSAPIError(str(error), code=409, hint="版本冲突，写入已拒绝；原稿和原快照保留，未自动重试。\n" + "\n".join(paths)) from error


def _register(api, project, items):
    for item in items:
        _, actual = api._insert_project_item(project, item["objectType"], [item.get(f"objectValue{i}", "") for i in range(1, 5)],
                                             action=1 if item.get("deleted") else 0)
        if "objectId1" in item and api._project_item_key(actual) != api._project_item_key(item):
            raise api.PSAPIError("Project 完整键与服务端返回的键不同。")


def _item(typ, *values):
    return dict(objectType=typ, deleted=False, **{f"objectValue{i+1}": v for i, v in enumerate(list(values) + [" "]*(4-len(values)))})


def _create_indexes(api, indexes):
    """Build create-only wire data. The server generates the primary index from Key fields."""
    if not isinstance(indexes, list):
        raise api.PSAPIError("indexes 必须是数组。")
    result, seen = [], set()
    for item in indexes:
        key = item.get("indexId") if isinstance(item, dict) else None
        if not isinstance(key, str) or not re.fullmatch(r"[A-Z0-9]", key):
            raise api.PSAPIError("indexId 使用单个 A-Z 或 0-9，主索引 _ 由 Key 字段生成。")
        if key in seen:
            raise api.PSAPIError(f"indexId 重复 {key}。")
        seen.add(key)
        expected = "4" if key.isalpha() else "3"
        if str(item.get("indexType", expected)) != expected:
            raise api.PSAPIError(f"索引 {key} 需要 indexType={expected}。")
        comment = item.get("comment", "")
        if not isinstance(comment, str) or (expected == "4" and not comment.strip()):
            raise api.PSAPIError(f"索引 {key} 需要有效的 comment，用户索引备注不能为空。")
        fields = item.get("indexFields")
        if not isinstance(fields, list) or not fields:
            raise api.PSAPIError(f"索引 {key} 需要非空 indexFields。")
        for field in fields:
            if (not isinstance(field, dict) or not isinstance(field.get("fieldName"), str)
                    or not field["fieldName"].strip() or str(field.get("ascDesc", 1)) not in ("0", "1")):
                raise api.PSAPIError(f"请检查索引 {key} 的 fieldName 和 ascDesc。")
        result.append(dict(item, indexType=expected, comment=api.json_escape(comment)))
    return result


def _check_created_indexes(api, patch, after):
    rows = after.get("indexes", [])
    for index in patch.get("indexes", []):
        key = index["indexId"]
        found = [row for row in rows if row.get("indexId") == key]
        expected = [(f["fieldName"], str(f.get("ascDesc", 1))) for f in index["indexFields"]]
        if (len(found) != 1 or found[0].get("indexType") != (4 if key.isalpha() else 3)
                or (found[0].get("comment") or "").strip() != index.get("comment", "").strip()
                or [(f.get("fieldName"), str(f.get("ascDesc"))) for f in found[0].get("indexFields", [])] != expected):
            raise api.PSAPIError(f"索引 {key} 的类型、备注或键顺序回读不符。")
    if patch.get("recordType") in (0, 7) and any("Key" in f.get("fieldProperty", []) for f in patch.get("fields", [])):
        primary = [row for row in rows if row.get("indexId") == "_"]
        if len(primary) != 1 or primary[0].get("indexType") != 1:
            raise api.PSAPIError("主索引 _ 缺失或类型不符。")


def _check_patch(api, kind, before, after, patch):
    target = after.get("fields", [{}])[0] if kind == "field" else after
    if kind == "field":
        for key, value in patch.items():
            if key in target and key not in ("fieldName", "labels", "expectedVersion", "fieldType") and target[key] != value:
                raise api.PSAPIError(f"Field 回读不符：{key}")
        for label in patch.get("labels", []):
            found = [x for x in target.get("labels", []) if x.get("labelId") == label.get("labelId")]
            if len(found) != 1 or any(found[0].get(k) != v for k, v in label.items()):
                raise api.PSAPIError("Field 标签回读不符。")
    else:
        for key in ("descr", "comment", "optTrigFlag"):
            if key in patch and target.get(key) != patch[key]:
                raise api.PSAPIError(f"Record 回读不符：{key}")
        for field in patch.get("fields", []):
            found = [f for f in target.get("fields", []) if f.get("fieldName") == field.get("fieldName")]
            if len(found) != 1:
                raise api.PSAPIError("Record 字段回读缺少目标。")
            for key in ("fieldProperty", "editTable", "labelId", "defaultRecName", "defaultFieldName", "unmappedUseEdit"):
                if key in field and (set(found[0].get(key, [])) != set(field[key]) if key == "fieldProperty" else found[0].get(key) != field[key]):
                    raise api.PSAPIError(f"Record 字段属性回读不符：{field['fieldName']}.{key}")


def _check_label_delete(api, before, after, label_id, replacement, dry):
    if after.get("exists") is not True:
        raise api.PSAPIError("Label 删除后 Field 定义缺失。")
    old = before.get("fields", [])
    fresh = after.get("fields", [])
    if len(old) != 1 or len(fresh) != 1:
        raise api.PSAPIError("Label 删除回读缺少精确 Field。")
    expected = []
    for label in old[0].get("labels", []):
        if not dry and label.get("labelId") == label_id:
            continue
        label = dict(label)
        if not dry and replacement:
            label["defaultLabel"] = int(label.get("labelId") == replacement)
        expected.append(label)
    by_id = lambda rows: sorted(rows, key=lambda row: row["labelId"])
    if by_id(fresh[0].get("labels", [])) != by_id(expected):
        raise api.PSAPIError("Label 删除回读不符：目标、其余标签或默认替代不一致。")
    for key, value in old[0].items():
        if key not in ("labels", "version", "beforeVersion", "fieldVersion", "lastUpdate") and fresh[0].get(key) != value:
            raise api.PSAPIError(f"Label 删除改变了其他 Field 属性：{key}")


def _oracle_view_statement(api, statements):
    """Match Application Designer's GBL Oracle selection even on older handlers."""
    oracle, default = [], []
    for stmt in statements:
        if stmt.get("market") != "GBL":
            continue
        try:
            platform = api._normalize_dbtype(stmt.get("dbType", ""))
        except api.PSAPIError:
            # Keep other PeopleTools platforms visible without selecting them.
            continue
        if platform == "2":
            oracle.append(stmt)
        elif platform == "":
            default.append(stmt)
    # AD takes the first Oracle row or last default row in descending EFFDT order.
    if oracle:
        return max(oracle, key=lambda s: s["effdt"])
    return min(default, key=lambda s: s["effdt"], default=None)


def _view_key(stmt):
    return {k: stmt[k] for k in ("market", "dbType", "effdt")} if stmt else None


def _view_write_target(api, statements, saved, result):
    selected = _oracle_view_statement(api, statements)
    key = _view_key(selected)
    used = key is not None and _view_key(saved) == key
    if (("buildStatement" in result and result["buildStatement"] != key) or
            ("usedForBuild" in result and result["usedForBuild"] is not used)):
        raise api.PSAPIError("服务端报告的 Build SQL 与回读结果不符，请核对 market、dbType 和 effdt。")
    result.update(buildStatement=key, usedForBuild=used)
    if not used:
        result["warning"] = ("已保存指定的 SQL，但 Oracle AD Build 不使用这条语句。"
                             "请用 record view-sql --json 核对 usedForBuild 为 true 的文件。")


def execute(api, args):
    kind = args.cmd
    name = (args.name if kind == "field" else args.recname).upper()
    maximum = 18 if kind == "field" else 15
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0," + str(maximum-1) + "}", name):
        raise api.PSAPIError("无效的定义名称。")
    if kind == 'field' and getattr(args, 'language', None) is not None and args.op != 'translate-xlat':
        raise api.PSAPIError('只有 field translate-xlat 接受 --language，基准值命令不写单条译文。')
    if kind == 'field' and args.op.endswith('-xlat'):
        from xlat_operations import execute as xlat_execute
        return xlat_execute(api, args, name)
    if kind == 'field' and any(getattr(args, a, None) is not None for a in ('value','effdt','long_name','short_name','status')):
        raise api.PSAPIError('XLAT 参数仅用于 list/add/modify/translate/delete-xlat。')
    endpoint = ENDPOINTS[kind]
    identity = {"fieldName" if kind == "field" else "recordName": name}
    op = args.op
    label_id = replacement = None
    if op == "delete-label":
        label_id = getattr(args, "label_id", None)
        replacement = getattr(args, "replacement_label_id", None)
        if not isinstance(label_id, str) or not label_id.strip() or len(label_id) > 18:
            raise api.PSAPIError("delete-label 需要非空且不超过 18 字符的 --label-id。")
        label_id = label_id.upper()
        if replacement is not None:
            if not replacement.strip() or len(replacement) > 18 or replacement.upper() == label_id:
                raise api.PSAPIError("--replacement-label-id 必须是不同的非空 Label ID，最长 18 字符。")
            replacement = replacement.upper()
    elif getattr(args, "label_id", None) is not None or getattr(args, "replacement_label_id", None) is not None:
        raise api.PSAPIError("Label 参数只用于 field delete-label。")
    if op == "merge":
        from edit_merge import command
        return command(api, args, kind, name)
    if op == "struct":
        data = _read(api, kind, name)
        path = _save(api, kind, name, data)
        if getattr(args, "draft", None):
            baseline = snapshots.read(api, path)
            draft = snapshots.draft_file(api, args.draft, {}, baseline)
            data = dict(data, draftPath=str(draft), draftSnapshotPath=str(snapshots.sidecar(draft)))
            if not args.json and kind == "record" and data.get("exists"):
                print(f"Draft: {draft}")
        if getattr(args, "json", False) or kind == "field" or not data.get("exists"):
            print(json.dumps(dict(data, snapshotPath=str(path)), ensure_ascii=False, indent=2))
        else:
            api._print_record_struct(data)
            print(f"version: {data.get('version')}\nSnapshot: {path}")
        return data
    if op in ("view-code", "modify-code", "delete-code", "delete-field"):
        if not args.fieldname or (op != "delete-field" and not args.event):
            raise api.PSAPIError("需要 --fieldname；程序操作还需要 --event。")
    if op == "view-code":
        data = api._api_call(endpoint, dict(identity, operationType="viewPeopleCode", fieldName=args.fieldname, event=args.event))
        _save(api, kind, name, data, editor_index(api, kind, name, fieldName=args.fieldname, event=args.event), "code", indexed=True, fieldName=args.fieldname, event=args.event)
        file, sidecar = _save_text(api, kind, name, data, "code", data.get("peoplecode") or "", fieldName=args.fieldname, event=args.event)
        if getattr(args, "json", False):
            print(json.dumps(dict(data, cachePath=str(file), snapshotPath=str(sidecar)), ensure_ascii=False, indent=2))
        else:
            print((data.get("peoplecode") or "") + f"\nCached: {file}\nSnapshot: {sidecar}\nversion: {data.get('version')}")
        return data
    if op == "view-sql":
        data = api._api_call(endpoint, dict(identity, operationType="viewSQL"))
        statements = data.get("statements") or []
        selected = _oracle_view_statement(api, statements)
        # Keep files and statements paired. Never change a file's bound statement.
        ordered = sorted(statements, key=lambda s: s is not selected)
        files = []
        for stmt in ordered or [dict(market="GBL", dbType=" ", effdt="1900-01-01", sqlText="")]:
            file, sidecar = _save_text(api, kind, name, data, "sql", stmt.get("sqlText") or "", statement=stmt)
            if getattr(args, "json", False):
                files.append(dict(**_view_key(stmt), usedForBuild=stmt is selected,
                                  cachePath=str(file), snapshotPath=str(sidecar)))
            else:
                label = "Oracle AD Build" if stmt is selected else ("其他 SQL" if statements else "新建默认 SQL")
                print(f"{label}: {stmt['market']} / dbType={stmt['dbType']} / {stmt['effdt']}")
                print((stmt.get("sqlText") or "") + f"\nCached: {file}\nSnapshot: {sidecar}\nversion: {data.get('version')}")
        if getattr(args, "json", False):
            print(json.dumps(dict(data, statements=ordered, buildStatement=_view_key(selected), files=files),
                             ensure_ascii=False, indent=2))
        return data
    dry = bool(getattr(args, "dry_run", False))
    preview_alter = dry and kind == "record" and op == "alter"
    if dry and not preview_alter and op not in ("delete", "delete-code", "delete-field", "delete-label"):
        raise api.PSAPIError("--dry-run 仅用于删除或多实例临时表 alter。")
    before = _snapshot(api, args, kind, name)
    project = args.project
    if not preview_alter:
        project = project or api._active_project()
        if not project:
            raise api.PSAPIError("写操作需要 --project 或已确认的当前 Project。")
        api._require_project(project)
    payload = dict(identity, expectedVersion=before.get('version'))
    if preview_alter:
        # Older handlers could ignore a dryRun flag on buildRecord. Never probe by sending DDL.
        import server_capabilities as capabilities
        if before.get("recordType") != 7 or before.get("recordVersionControl") != 2 or args.file:
            raise api.PSAPIError("alter --dry-run 仅预检多实例临时表，需原生版本的结构快照且不支持回填文件。")
        report = capabilities.fetch(api)
        if report is None or capabilities.value(report, "record", "alterTempInstancesVersion") != 1:
            raise api.PSAPIError("服务端未确认支持多实例临时表预检，未发送 Alter 请求。")
        payload["dryRun"] = True
    payload["operationType"] = ({"create": "createField", "modify": "modifyField", "delete": "deleteField", "delete-label": "deleteLabel"}[op]
                                 if kind == "field" else RECORD_OPS[op])
    if kind == "record" and op == "alter" and args.file:
        alter_input = api._load_json_arg(args.file, "Alter 回填 JSON")
        if not isinstance(alter_input, dict) or set(alter_input) != {"alterValues"}:
            raise api.PSAPIError("Alter JSON 必须是仅含 alterValues 的对象。")
        values = alter_input.get("alterValues")
        if not isinstance(values, list) or len(values) > 100:
            raise api.PSAPIError("alterValues 必须是最多 100 项的数组。")
        normalized, seen = [], set()
        for index, item in enumerate(values, 1):
            if not isinstance(item, dict) or set(item) != {"fieldName", "value"}:
                raise api.PSAPIError(f"alterValues[{index}] 必须仅含 fieldName 和 value。")
            field = item["fieldName"]
            value = item["value"]
            if not isinstance(field, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,17}", field):
                raise api.PSAPIError(f"alterValues[{index}].fieldName 格式无效。")
            if not isinstance(value, str) or not value:
                raise api.PSAPIError(f"alterValues[{index}].value 必须是非空字符串。")
            if len(value) > 4000 or "\x00" in value:
                raise api.PSAPIError(f"alterValues[{index}].value 最多 4000 字符且不能包含 NUL。")
            folded = field.upper()
            if folded in seen:
                raise api.PSAPIError(f"alterValues 字段重复：{field}")
            seen.add(folded)
            normalized.append({"fieldName": field, "value": value})
        _require_alter_values_capability(api)
        payload["alterValues"] = normalized
    if kind == "record" and before.get("recordVersionControl") == 2 and op in ("delete", "delete-field", "build", "alter", "create-view"):
        if not isinstance(before.get("dependentVersions"), dict):
            raise api.PSAPIError("Record 原始快照缺少关联定义的数据库版本。")
        payload["expectedDependentVersions"] = before["dependentVersions"]
    if op == "delete-label":
        payload["labelId"] = label_id
        if replacement is not None:
            payload["replacementLabelId"] = replacement
    patch = None
    text = None
    if op in ("create", "modify"):
        if not args.file:
            raise api.PSAPIError("需要 UTF-8 JSON 文件或 JSON 参数。")
        patch_file = op == "modify" and not str(args.file).lstrip().startswith(("{", "["))
        if patch_file:
            from definition_preview import _load
            try:
                patch = _load(Path(args.file))
            except ValueError as exc:
                raise api.PSAPIError(str(exc)) from exc
        else:
            patch = api._load_json_arg(args.file, "定义 JSON")
        if not isinstance(patch, dict):
            raise api.PSAPIError("定义 JSON 必须是对象。")
        if kind == "field":
            if "fields" in patch:
                rows = patch["fields"]
                if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
                    raise api.PSAPIError("field 命令每次只写一个精确 Field。")
                patch = rows[0]
            if patch.get("fieldName", name) != name:
                raise api.PSAPIError("JSON fieldName 与命令参数不同。")
            patch = dict(patch, fieldName=name)
            wire = dict(patch, expectedVersion=before.get('version'))
            if "comment" in wire: wire["comment"] = api.json_escape(wire["comment"])
            payload["fields"] = [wire]
        else:
            if patch.get("recordName", name) != name or patch.get("recName", name) != name:
                raise api.PSAPIError("JSON Record 名称与命令参数不同。")
            if any(k in patch for k in ("operationType", "expectedVersion", "expectedDependentVersions", "dryRun")):
                raise api.PSAPIError("JSON 不应覆盖操作、版本或 dryRun。")
            payload.update(patch)
            if op == "create" and "indexes" in patch:
                payload["indexes"] = _create_indexes(api, patch["indexes"])
            if "comment" in payload: payload["comment"] = api.json_escape(payload["comment"])
        if patch_file:
            snapshots.bind(api, args.file, before)
    if op in ("modify-code", "modify-sql"):
        if not args.file or not Path(args.file).is_file():
            raise api.PSAPIError("修改代码/SQL 需要本地 UTF-8 文件及下载时的版本快照。")
        with Path(args.file).open(encoding="utf-8-sig", newline="" if op == "modify-sql" else None) as stream:
            text = stream.read()
        if not text.strip(): raise api.PSAPIError("空白正文不能作为删除。")
        payload["peoplecode" if op == "modify-code" else "sqlText"] = api.json_escape(text)
        if op == "modify-sql":
            payload["formatSqlForAD"] = True
            for k in ("market", "dbType", "effdt"):
                if k in before["statement"]: payload[k] = before["statement"][k]
            if isinstance(payload.get("dbType"), int):
                payload["dbType"] = api._normalize_dbtype(str(payload["dbType"]))
    if op in ("modify-code", "delete-code", "delete-field"):
        payload["fieldName"] = args.fieldname
        if op != "delete-field": payload["event"] = args.event
    if op in ("build", "alter", "create-view"):
        payload[{"build": "createTable", "alter": "alterTable", "create-view": "createView"}[op]] = [name]
    wrote = False
    try:
        backup_path = None
        if op.startswith("delete"):
            payload["dryRun"] = dry
            backup = dict(before)
            if op == "delete-label":
                plan = api._api_call(endpoint, dict(payload, dryRun=True))
                if (plan.get("fieldName") != name or plan.get("labelId") != label_id or
                        plan.get("replacementLabelId") != (replacement or "") or
                        plan.get("deleted") is not False or plan.get("dryRun") is not True or
                        plan.get("version") != before.get('version') or
                        not isinstance(plan.get("labelBackup"), dict) or plan["labelBackup"].get("labelId") != label_id or
                        not isinstance(plan.get("translations"), list) or not isinstance(plan.get("contexts"), list)):
                    raise api.PSAPIError("Label 删除预览缺少正确定位、版本或恢复数据，尚未执行删除。")
                backup["deletePlan"] = plan
            elif op == "delete-code":
                code = api._api_call(endpoint, dict(identity, operationType="viewPeopleCode", fieldName=args.fieldname, event=args.event))
                if code.get("version") != before.get('version'):
                    raise api.PSAPIError("VERSION_CONFLICT: 程序读取版本与删除基线不同", code=409)
                if not code.get("programExists"): raise api.PSAPIError("目标原生程序不存在。")
                backup["programs"] = [code]
                payload["expectedCode"] = api.json_escape(code.get("peoplecode") or "")
            elif kind == "record":
                plan = api._api_call(endpoint, dict(payload, dryRun=True))
                backup["deletePlan"] = plan
                backup["programs"] = []
                for item in plan.get("projectItems", []):
                    if item.get("objectType") == 8:
                        backup["programs"].append(api._api_call(endpoint, dict(recordName=item["objectValue1"], fieldName=item["objectValue2"],
                            event=item["objectValue3"], operationType="viewPeopleCode")))
                backup["viewSQL"] = api._api_call(endpoint, dict(identity, operationType="viewSQL"))
            backup_path = (api._artifact_dir() / f"delete_{time.time_ns()}_{kind}_{name}.json").resolve()
            api._write_json_atomic(backup_path, backup)
        result = api._api_call(endpoint, payload)
        wrote = not dry
        fresh = _read(api, kind, name)
        if op not in ("delete-code", "modify-code", "modify-sql") and before.get(kind + "VersionControl") == 2:
            if native_version(api, fresh, "versionExists") != native_version(api, result, "versionExists"):
                raise api.PSAPIError("写入结果与数据库结构版本回读不符。")
        items = []
        if preview_alter:
            tables = result.get("tables")
            if (result.get("dryRun") is not True or result.get("changedTables") != 0
                    or result.get("recordName") != name or fresh.get("version") != before["version"]
                    or not isinstance(tables, list) or len(tables) < 2
                    or any(not isinstance(t, dict) or t.get("status") not in ("PLANNED", "UNCHANGED")
                           or t.get("tableName") != str(result.get("tableName")) + (str(i) if i else "")
                           for i, t in enumerate(tables))):
                raise api.PSAPIError("服务端未确认完整的多实例预检结果，请核对版本和物理状态。")
        elif op.startswith("delete"):
            if result.get("deleted") is not (not dry) or result.get("dryRun") is not dry:
                raise api.PSAPIError("服务端未确认删除状态，请检查当前对象。")
            if op == "delete-code":
                actual = api._api_call(endpoint, dict(identity, operationType="viewPeopleCode", fieldName=args.fieldname, event=args.event))
                if before.get("recordVersionControl") == 2 and native_version(api, actual, "versionExists") != native_version(api, result, "versionExists"):
                    raise api.PSAPIError("正文回读与写入版本不符。")
                if actual.get("programExists") is not dry:
                    raise api.PSAPIError("独立回读程序存在状态不符。")
                item = result.get("projectItem")
                items = [dict(item, deleted=True)] if isinstance(item, dict) else []
            else:
                items = result.get("projectItems", [])
                if op == "delete-label":
                    if result.get("labelId") != label_id or result.get("replacementLabelId") != (replacement or ""):
                        raise api.PSAPIError("Label 删除响应的定位或替代不符。")
                    _check_label_delete(api, before, fresh, label_id, replacement, dry)
                    present = any(label.get("labelId") == label_id for label in fresh["fields"][0].get("labels", []))
                    if len(items) != 1 or items[0].get("objectType") != 2 or items[0].get("objectValue1") != name or items[0].get("objectId1") != 6 or items[0].get("objectId2") != 0 or items[0].get("deleted") is not False:
                        raise api.PSAPIError("Label 删除必须登记父 Field 的完整 Copy 键。")
                elif op == "delete-field":
                    present = any(f.get("fieldName") == args.fieldname for f in fresh.get("fields", []))
                else:
                    present = fresh.get("exists")
                if present is not dry: raise api.PSAPIError("独立回读定义/字段存在状态不符。")
            required = {"objectType", "deleted"} | {f"objectId{i}" for i in range(1, 5)} | {f"objectValue{i}" for i in range(1, 5)}
            if not items or any(not isinstance(i, dict) or not required <= i.keys() for i in items):
                raise api.PSAPIError("删除响应缺少完整工程键。")
            if dry and (actual if op == "delete-code" else fresh).get("version") != before.get('version'):
                raise api.PSAPIError("dry-run 期间版本发生变化，请重新读取。")
        else:
            if fresh.get("exists") is not True: raise api.PSAPIError("写后回读缺少目标定义。")
            if patch is not None: _check_patch(api, kind, before, fresh, patch)
            if kind == "record" and op == "create":
                _check_created_indexes(api, patch, fresh)
            items = result.get("projectItems") or [_item(2 if kind == "field" else 0, name)]
            if op == "modify-code":
                actual = api._api_call(endpoint, dict(identity, operationType="viewPeopleCode", fieldName=args.fieldname, event=args.event))
                if before.get("recordVersionControl") == 2 and native_version(api, actual, "versionExists") != native_version(api, result, "versionExists"):
                    raise api.PSAPIError("正文回读与写入版本不符。")
                if api._peoplecode_signature(actual.get("peoplecode")) != api._peoplecode_signature(text):
                    raise api.PSAPIError("程序写后独立回读不符。")
                if not any(i.get("objectType") == 8 and i.get("objectValue1") == name and i.get("objectValue2") == args.fieldname and i.get("objectValue3") == args.event for i in items):
                    items.append(_item(8, name, args.fieldname, args.event))
                work, base = _save_text(api, kind, name, actual, "code", actual["peoplecode"], fieldName=args.fieldname, event=args.event)
                result.update(savedFilePath=str(work), savedSnapshotPath=str(base))
            if op == "modify-sql":
                actual = api._api_call(endpoint, dict(identity, operationType="viewSQL"))
                if before.get("recordVersionControl") == 2 and native_version(api, actual, "versionExists") != native_version(api, result, "versionExists"):
                    raise api.PSAPIError("正文回读与写入版本不符。")
                stmts = [s for s in actual.get("statements", []) if s.get("market") == payload.get("market") and
                         s.get("effdt") == payload.get("effdt") and
                         api._normalize_dbtype(str(s.get("dbType", ""))) == api._normalize_dbtype(str(payload.get("dbType", "")))]
                if len(stmts) != 1 or stmts[0].get("sqlText") != expected_text(api, text, result):
                    raise api.PSAPIError("View SQL 写后独立回读不符。")
                _view_write_target(api, actual["statements"], stmts[0], result)
                if any(i.get("objectType") == 65 for i in items):
                    raise api.PSAPIError("服务端将视图 SQL 错误登记为 Relationships；请部署修正后的 CoreOperRecordDefn。")
                if not any(i.get("objectType") == OBJECT_TYPES["sql"] and i.get("objectValue1") == name and str(i.get("objectValue2")) == "2" for i in items):
                    items.append(_item(OBJECT_TYPES["sql"], name, "2"))
                work, base = _save_text(api, kind, name, actual, "sql", stmts[0]["sqlText"], statement=stmts[0])
                result.update(savedFilePath=str(work), savedSnapshotPath=str(base))
        if not dry:
            try:
                _register(api, project, items)
            except (api.PSAPIError, SystemExit) as exc:
                recovery = api._artifact_dir() / f"registration_pending_{time.time_ns()}.json"
                api._write_json_atomic(recovery, dict(result, project=project, projectItems=items, registrationPending=True))
                raise api.PSAPIError(f"定义操作已成功，Project 登记失败。恢复记录：{recovery}；按完整键补登记，勿重复删除/写入。") from exc
            result["structureSnapshotPath"] = str(_save(api, kind, name, fresh))
        result.update(environment=api.ENVIRONMENT, project=project, readbackVerified=True, projectItems=items)
        if backup_path: result["snapshotPath"] = str(backup_path)
        if args.output: api._write_json_atomic(Path(args.output).resolve(), result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result
    except api.PSAPIError as exc:
        if exc.code == 409 and not wrote: _conflict(api, args, kind, name, exc, before, patch, text)
        if wrote:
            raise api.PSAPIError("服务端已确认写入；后续验证或登记失败，请读取当前状态后处理，勿盲目重试。", hint=str(exc)) from exc
        raise
