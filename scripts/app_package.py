"""Application-package edits use the version of the user's downloaded snapshot."""
import hashlib
import json
import re
import time
from pathlib import Path
import edit_snapshots as snapshots
from definition_operations import header_patch, verify_header

ENDPOINT = "AI_OPER_APP_PKG_POST.v1/"
OPERATIONS = {"modify-code": "modifyPeopleCode", "insert-class": "insertClass",
              "create-root": "createApplicationPackage", "modify-root": "modifyApplicationPackage",
              "insert-package": "insertPackage", "delete-class": "deleteClass",
              "delete-package": "deletePackage", "delete-root": "deleteApplicationPackage"}


def _context(api, root):
    # Bind snapshots to the actual server and identity, not just an environment label.
    return dict(environment=api.ENVIRONMENT, baseUrl=api.BASE_URL, node=api.NODE,
                username=api.USERNAME, packageRoot=root)


def _structure_path(api, root):
    identity = json.dumps(_context(api, root), sort_keys=True).encode()
    name = api._safe_filename(root) + "_" + hashlib.sha256(identity).hexdigest()[:16]
    return (api._artifact_dir() / (name + ".structure.json")).resolve()


def _save_structure(api, root, data, path=None):
    return snapshots.capture(api, path or _structure_path(api, root),
                             dict(data, **_context(api, root)), fixed=path is not None)


def _save_code(api, root, path, data, prefix=""):
    # A unique conflict download never overwrites the user's edited working copy.
    identity = json.dumps(dict(_context(api, root), classPath=path), sort_keys=True).encode()
    key = hashlib.sha256(identity).hexdigest()[:16]
    # Keep the identity before the human-readable part: long paths are truncated.
    file = api._cache_artifact(prefix + key + "_" + path, ".pcode", data.get("peoplecode") or "")
    sidecar = Path(str(file) + ".snapshot.json")
    snapshots.capture(api, sidecar, dict(data, **_context(api, root), classPath=path,
                                         sourcePath=str(file)), fixed=True)
    return file, sidecar


def _snapshot(api, args):
    supplied = getattr(args, "snapshot", None)
    if supplied:
        path = Path(supplied).resolve()
    elif args.op == "modify-code" and args.file:
        path = Path(str(Path(args.file).resolve()) + ".snapshot.json")
    else:
        path = snapshots.resolve(api, _structure_path(api, args.pkg))
    if not path.is_file():
        raise api.PSAPIError("缺少版本快照：先运行 app-pkg struct/view-code，再使用下载的文件或 --snapshot。")
    try:
        data = snapshots.read(api, path, args.file if args.op == "modify-code" else None)
    except (OSError, ValueError) as exc:
        raise api.PSAPIError(f"版本快照无法读取：{path}") from exc
    if not isinstance(data, dict) or any(data.get(k) != v for k, v in _context(api, args.pkg).items()):
        raise api.PSAPIError("版本快照的环境、服务器、账号或包根与当前请求不同。")
    code_op = args.op in ("modify-code", "delete-code")
    tree = data.get("packageTree")
    if code_op and (args.op == "modify-code" or not isinstance(tree, dict)):
        if data.get("classPath") != args.classpath or "peoplecode" not in data:
            raise api.PSAPIError("请使用目标类 view-code 返回的原始代码快照。")
    elif not isinstance(tree, dict):
        raise api.PSAPIError("包结构操作需要 struct 返回的原始快照。")

    version = data.get("version")
    if isinstance(version, str) and version.startswith("ap1:") and len(version) > 4:
        return data
    if args.op == "delete-code" and isinstance(tree, dict):
        node = next((n for n in _flatten(tree) if n.get("nodeType") == "class"
                     and n.get("classPath") == args.classpath), {})
        version = node.get("programVersion")
        data = dict(data, version=version)
    if type(version) is int and version >= 0:
        return data
    if "version" not in data and (
        (args.op == "create-root" and data.get("exists") is False) or
        (args.op == "modify-code" and data.get("programExists") is False)
    ):
        # A confirmed absent root or empty class has no numeric version on the read API.
        return dict(data, version=None)
    raise api.PSAPIError("缺少有效的原始数字版本或整包令牌，请核对定义与快照。")


def _flatten(node):
    yield node
    for child in node.get("children", []):
        yield from _flatten(child)


def _verify_version(api, before, result, owner):
    # A class program and its package tree have independent database versions.
    if isinstance(before.get("version"), str):  # Legacy ap1 deployment.
        return
    if (type(result.get("version")) is not int or result["version"] < 0
            or type(owner.get("version")) is not int or owner["version"] != result["version"]):
        raise api.PSAPIError("写入响应与版本所属对象的独立回读不一致。", code=409)


def _conflict(api, args, error, before, code):
    prefix = f"conflict_{time.time_ns()}_"
    files = []
    try:
        data = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, operationType="default"))
        path = api._artifact_dir() / (prefix + api._safe_filename(args.pkg) + ".structure.json")
        files.append(str(_save_structure(api, args.pkg, data, path.resolve())))
        # For subtree deletion, retrieve every latest class source in its scope too.
        nodes = list(_flatten(data.get("packageTree", {})))
        if args.op == "modify-root":
            paths = []
        elif args.op in ("modify-code", "delete-code", "delete-class", "insert-class"):
            paths = [args.classpath]
        else:
            target = args.classpath or args.pkg
            paths = [n["classPath"] for n in nodes if n.get("nodeType") == "class"
                     and n.get("classPath", "").startswith(target + ":")]
        for path in paths:
            if not any(n.get("classPath") == path and n.get("nodeType") == "class" for n in nodes):
                continue
            latest = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, operationType="viewPeopleCode", classPath=path))
            files.extend(map(str, _save_code(api, args.pkg, path, latest, prefix)))
            if args.op == "modify-code":
                from edit_merge import compare_text
                files.append(compare_text(api, before.get("peoplecode"), code, latest.get("peoplecode")))
    except Exception as fetch_error:
        # The target may have been deleted. Preserve the original conflict outcome.
        files.append(f"最新状态读取失败：{fetch_error}")
    raise api.PSAPIError(str(error), hint="版本冲突，写入已拒绝；本地文件与原快照保留，未自动重试。\n最新内容：\n" + "\n".join(files), code=409) from error


def _register(api, project, items):
    for item in items:
        values = [item.get(f"objectValue{i}", "") for i in range(1, 5)]
        _, actual = api._insert_project_item(project, item["objectType"], values,
                                             action=1 if item.get("deleted") else 0)
        if "objectId1" in item and api._project_item_key(actual) != api._project_item_key(item):
            raise api.PSAPIError("Project 完整键与删除计划返回值不同。")


def _copy_items(path, package=False, program=False):
    parts = path.split(":")
    depth = len(parts) if package else len(parts)-1
    rows = []
    for n in range(1, depth+1):
        q = "." if n == 1 else ":" if n == 2 else parts[1]
        values = [parts[n-1], parts[0], q, ""]
        rows.append(dict(objectType=57, deleted=False,
                         **{f"objectValue{i+1}": v for i, v in enumerate(values)}))
    if program:
        values = parts + [""]*(4-len(parts))
        rows.append(dict(objectType=58, deleted=False,
                         **{f"objectValue{i+1}": v for i, v in enumerate(values)}))
    return rows


def execute(api, args):
    op = args.op
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,29}", args.pkg):
        raise api.PSAPIError("packageRoot 必须以字母开头，最多 30 个字母、数字或下划线。")
    path = args.classpath
    if args.file and op not in ('modify-code', 'insert-class'):
        raise api.PSAPIError('仅 insert-class 和 modify-code 接受类代码文件。')
    if op == 'modify-root':
        if args.file or path:
            raise api.PSAPIError('modify-root 仅接受根包名，不接受子路径或代码文件。')
        update = header_patch(api, args)
    if op in ("create-root", "modify-root", "delete-root"):
        path = path or args.pkg
        args.classpath = path
        minimum, maximum = 1, 1
    else:
        minimum, maximum = (2, 3) if op in ("insert-package", "delete-package") else (2, 4)
    if op != "struct":
        parts = (path or "").split(":")
        if not minimum <= len(parts) <= maximum or parts[0] != args.pkg or any(
                not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,29}", p) for p in parts):
            raise api.PSAPIError("classPath 必须是给定根包下的完整有效路径。")
    payload = dict(packageRoot=args.pkg)
    if op not in ('create-root', 'modify-root') and any(getattr(args, attr, None) is not None for attr in ('descr','comment')):
        raise api.PSAPIError('--descr/--comment 仅适用于 create-root 和 modify-root。')
    if op == "struct":
        data = api._api_call(ENDPOINT, dict(payload, operationType="default"))
        snapshot = _save_structure(api, args.pkg, data)
        if getattr(args, "json", False):
            print(json.dumps(dict(data, snapshotPath=str(snapshot)), ensure_ascii=False, indent=2))
        else:
            if data.get('exists') is False:
                print(f'Application package 不存在：{args.pkg}')
            else:
                api._print_pkg_tree(data.get("packageTree", {}), 0)
            print(f"version: {data.get('version', '服务端未部署版本校验')}\nSnapshot: {snapshot}")
        return data
    payload["classPath"] = path
    if op == "view-code":
        data = api._api_call(ENDPOINT, dict(payload, operationType="viewPeopleCode"))
        file, sidecar = _save_code(api, args.pkg, path, data)
        if getattr(args, "json", False):
            print(json.dumps(dict(data, cachePath=str(file), snapshotPath=str(sidecar)),
                             ensure_ascii=False, indent=2))
        else:
            print(data.get("peoplecode") or "")
            print(f"Cached: {file}\nSnapshot: {sidecar}\nversion: {data.get('version', '服务端未部署版本校验')}")
        return data
    if getattr(args, "dry_run", False) and op not in ("modify-root", "delete-code", "delete-class", "delete-package", "delete-root"):
        raise api.PSAPIError("--dry-run 仅支持根包修改和删除。")
    before = _snapshot(api, args)
    if op == 'create-root':
        if before.get('exists') is not False or (before['version'] is not None and before.get('rootPackageCreationVersion', 0) < 1):
            raise api.PSAPIError('create-root 需要新版接口返回的不存在名称快照；已有根包不会被覆盖。')
        if getattr(args, 'descr', None) is not None:
            if len(args.descr) > 30:
                raise api.PSAPIError('根包描述最长 30 字符；尚未写入。')
            payload['descr'] = args.descr
        if getattr(args, 'comment', None) is not None:
            payload['comment'] = api.json_escape(args.comment)
    payload["expectedVersion"] = before["version"]
    project = args.project or api._active_project()
    if not project:
        raise api.PSAPIError("写操作需要 --project 或当前已确认的 Project。")
    api._require_project(project)
    write_succeeded = False
    try:
        if op == 'modify-root':
            if before.get('exists') is not True or type(before['version']) is not int:
                raise api.PSAPIError('根包修改需要已存在定义的原生数字版本。')
            display = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, operationType="default"))
            if display.get('version') != before['version']:
                raise api.PSAPIError('原始根包快照已过期。', code=409)
            payload.update(update, dryRun=bool(args.dry_run))
            if 'comment' in update:
                payload['comment'] = api.json_escape(update['comment'])
        if op == "delete-code":
            result = api._delete_verified_peoplecode(ENDPOINT, payload, args)
            write_succeeded = not args.dry_run
            if not args.dry_run:
                fresh = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, operationType="default"))
                _save_structure(api, args.pkg, fresh)
            return result
        code = None
        if op == "modify-code" or (op == "insert-class" and args.file):
            if not args.file or not Path(args.file).is_file():
                raise api.PSAPIError(f"{op} 需要 UTF-8 PeopleCode 文件。")
            code = Path(args.file).read_text("utf-8-sig")
            if not code.strip():
                raise api.PSAPIError("空代码不能作为删除，请使用 delete-code。")
            payload["peoplecode"] = api.json_escape(code)
        dry = bool(args.dry_run)
        # Snapshot the entire affected subtree before any irreversible deletion.
        if op.startswith("delete-"):
            backup = dict(before)
            backup["programs"] = []
            for node in _flatten(before.get("packageTree", {})):
                cp = node.get("classPath", "")
                if node.get("nodeType") == "class" and (cp == path or cp.startswith(path+":")):
                    latest = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, classPath=cp, operationType="viewPeopleCode"))
                    backup["programs"].append(latest)
            backup_path = (api._artifact_dir() / f"delete_{time.time_ns()}_{api._safe_filename(path)}.json").resolve()
            api._write_json_atomic(backup_path, backup)
            payload["dryRun"] = dry
        result = api._api_call(ENDPOINT, dict(payload, operationType=OPERATIONS[op]))
        write_succeeded = not dry
        items = []
        if op == 'modify-root':
            fresh = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, operationType="default"))
            verify_header(api, display, fresh, update, result, dry, ae=False)
            items = result['projectItems']
        elif op.startswith("delete-"):
            if result.get("deleted") is not (not dry) or result.get("dryRun") is not dry:
                raise api.PSAPIError("服务端没有确认删除状态，请先读取当前状态。")
            items = result.get("projectItems")
            required = {"objectType", "deleted"} | {f"objectId{i}" for i in range(1, 5)} | {f"objectValue{i}" for i in range(1, 5)}
            if not isinstance(items, list) or not items or any(not isinstance(i, dict) or not required <= i.keys() for i in items):
                raise api.PSAPIError("删除响应缺少完整 Project 键，请检查当前状态。")
            if op == "delete-root" and not dry:
                # A missing root is expected, but arbitrary API errors are not proof of absence.
                items_found = api._search_items(api.search_request("apppkg", args.pkg))
                if any(i.get("packageId") == args.pkg and (not i.get("packageRoot") or
                       (i["packageRoot"] == args.pkg and i.get("qualifyPath") == ".")) for i in items_found):
                    raise api.PSAPIError("删除根包后的独立搜索仍找到该定义。")
                absent = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, operationType="default"))
                if absent.get('exists') is not False or absent.get('packageTree', {}).get('children'):
                    raise api.PSAPIError('删除根包后的独立结构回读未确认完整删除。')
                fresh = None
            else:
                fresh = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, operationType="default"))
                _verify_version(api, before, result, fresh)
                present = {n.get("classPath") for n in _flatten(fresh.get("packageTree", {}))}
                if (path in present) != dry:
                    raise api.PSAPIError("删除后的独立结构回读不符合预期。")
                if dry and fresh.get("version") != before["version"]:
                    raise api.PSAPIError("dry-run 期间版本变化，请重新读取。")
            result["snapshotPath"] = str(backup_path)
        else:
            fresh = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, operationType="default"))
            if op != "modify-code":
                _verify_version(api, before, result, fresh)
            if path not in {n.get("classPath") for n in _flatten(fresh.get("packageTree", {}))}:
                raise api.PSAPIError("写入后的独立结构回读缺少目标。")
            items = _copy_items(path, package=(op in ("insert-package", "create-root")), program=(code is not None))
            if op == 'create-root':
                if result.get('created') is not True or fresh.get('exists') is not True or result.get('version') != fresh.get('version'):
                    raise api.PSAPIError('根包创建后的状态或原始版本回读不符。')
                for attr in ('descr','comment'):
                    value = getattr(args, attr, None)
                    if value is not None and fresh.get(attr) != value:
                        raise api.PSAPIError('根包 '+attr+' 回读不符。')
                items = result.get('projectItems')
                if not isinstance(items, list) or len(items) != 1 or items[0].get('objectType') != 57:
                    raise api.PSAPIError('根包创建响应缺少完整工程登记键。')
            if code is not None:
                actual = api._api_call(ENDPOINT, dict(packageRoot=args.pkg, classPath=path, operationType="viewPeopleCode"))
                if op == "insert-class":
                    node = next(n for n in _flatten(fresh['packageTree']) if n.get('classPath') == path)
                    if (node.get('programExists') is not True or actual.get('programExists') is not True
                            or type(actual.get('version')) is not int or actual['version'] < 0
                            or node.get('programVersion') != actual['version']):
                        raise api.PSAPIError("新增类的程序版本与结构回读不一致，先检查已保存内容。")
                    result['programVersion'] = actual['version']
                else:
                    _verify_version(api, before, result, actual)
                if api._peoplecode_signature(actual.get("peoplecode")) != api._peoplecode_signature(code):
                    raise api.PSAPIError("代码保存后独立回读不符，请检查当前程序。")
                work, base = _save_code(api, args.pkg, path, actual)
                result.update(savedFilePath=str(work), savedSnapshotPath=str(base))
        if not dry:
            try:
                _register(api, project, items)
            except (api.PSAPIError, SystemExit) as exc:
                result.update(project=project, registrationPending=True, projectItems=items)
                recovery = api._artifact_dir() / f"registration_pending_{time.time_ns()}.json"
                api._write_json_atomic(recovery, result)
                raise api.PSAPIError(f"定义写入已成功，但 Project 登记失败。恢复记录：{recovery}；请按完整键补登记，勿重做删除/写入。") from exc
            if fresh is not None:
                result["structureSnapshotPath"] = str(_save_structure(api, args.pkg, fresh))
            elif op == "delete-root":
                # Keep the old snapshot as evidence; it will conflict if reused.
                pass
        result.update(environment=api.ENVIRONMENT, project=project, readbackVerified=True)
        if args.output:
            api._write_json_atomic(Path(args.output).resolve(), result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result
    except api.PSAPIError as exc:
        if exc.code == 409:
            if write_succeeded:
                raise api.PSAPIError("服务端已确认写入，但后续回读遇到并发变化；请读取当前状态，勿自动重试。", hint=str(exc)) from exc
            _conflict(api, args, exc, before, code if op == "modify-code" else None)
        if write_succeeded and op == 'insert-class':
            raise api.PSAPIError('新增类已提交，后续核对或登记失败。先核对类与程序，勿重复创建。', hint=str(exc)) from exc
        if write_succeeded and op == 'modify-root':
            raise api.PSAPIError('根包已提交，后续校验或登记失败。核对现状，勿重复写入。', hint=str(exc)) from exc
        raise
