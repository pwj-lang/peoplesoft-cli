"""Page writes use the original downloaded snapshot, including Activate code."""
import json
import time
from pathlib import Path
import edit_snapshots as snapshots

from definition_operations import editor_index, snapshot_version, _context, _path, _save, _save_text

ENDPOINT = 'AI_OPER_PAGE_DEFN.v1/'


def _activate_values(name, result, code):
    """Use the program's own Project key. A Page (5) alone does not export its PCM."""
    if (code.get('pageName'), code.get('event'), code.get('programExists')) != (name, 'Activate', True):
        raise ValueError('Activate 程序回读定位不符')
    if 'projectItem' not in result:
        # Older writers return versions only. The independent program read has both keys.
        return [code['pageName'], code['event'], '', '']
    item = result['projectItem']
    values = [item[f'objectValue{i}'] for i in range(1, 5)]
    if (item.get('objectType') != 44 or item.get('deleted') is not False
            or [item.get(f'objectId{i}') for i in range(1, 5)] != [9, 12, 0, 0]
            or [v.rstrip(' ') for v in values] != [name, 'Activate', '', '']):
        raise ValueError('Activate 工程成员键不符')
    return values


def read(api, name):
    return api._api_call(ENDPOINT, dict(pageName=name, operationType='struct', full=1))


def snapshot(api, args):
    code = args.op in ('modify-code', 'delete-code')
    supplied = getattr(args, 'snapshot', None)
    path = (Path(supplied).resolve() if supplied else
            Path(str(Path(args.file).resolve()) + '.snapshot.json') if code and args.file else
            snapshots.resolve(api, editor_index(api, 'page', args.pagename, event='Activate')) if code else _path(api, 'page', args.pagename))
    if not path.is_file():
        raise api.PSAPIError('缺少 Page 版本快照：先 page struct/view-code，或提供 --snapshot。')
    try:
        data = snapshots.read(api, path, args.file if code else None)
    except (OSError, ValueError) as exc:
        raise api.PSAPIError(f'无法读取 Page 快照：{path}') from exc
    if not isinstance(data, dict) or any(data.get(k) != v for k, v in _context(api, 'page', args.pagename).items()):
        raise api.PSAPIError('Page 快照的环境、服务器、账号或页面名称不符。')
    snapshot_version(api, data, 'pageVersionControl', 'p1:', legacy_unmarked=True)
    if data.get('artifactKind') != ('code' if code else 'structure'):
        raise api.PSAPIError('Page 操作需要对应的结构/代码原始快照。')
    return data


def conflict(api, args, error):
    paths = []
    try:
        prefix = f'conflict_{time.time_ns()}_'
        latest = read(api, args.pagename)
        paths.append(str(_save(api, 'page', args.pagename, latest,
            api._artifact_dir() / f'{prefix}{args.pagename}.structure.json')))
        if args.op in ('modify-code', 'delete-code') and latest.get('exists'):
            code = api._api_call(ENDPOINT, dict(pageName=args.pagename, operationType='viewPeopleCode'))
            paths.extend(map(str, _save_text(api, 'page', args.pagename, code, 'code',
                code.get('peoplecode') or '', prefix, event='Activate')))
            if args.op == 'modify-code':
                from edit_merge import compare_file
                paths.append(compare_file(api, args.file, snapshot(api, args), code))
    except Exception as exc:
        paths.append('最新状态读取失败：' + str(exc))
    raise api.PSAPIError(str(error), code=409, hint='Page 版本冲突，原稿和原快照保留，未重试写入。\n' + '\n'.join(paths)) from error


def fresh_baseline(api, args):
    original = snapshot(api, args)
    current = read(api, args.pagename)
    owner = current
    if args.op in ('modify-code', 'delete-code') and current.get('pageVersionControl') == 2 and current.get('exists'):
        owner = api._api_call(ENDPOINT, dict(pageName=args.pagename, operationType='viewPeopleCode'))
    if snapshot_version(api, owner, 'pageVersionControl', 'p1:', legacy_unmarked=True) != original.get('version'):
        conflict(api, args, api.PSAPIError('Page 已在原始快照之后被修改。', code=409))
    return original, current


def guarded_call(api, args, payload, version):
    try:
        return api._api_call(ENDPOINT, dict(payload, expectedVersion=version))
    except api.PSAPIError as exc:
        if exc.code == 409:
            conflict(api, args, exc)
        raise


def _apply_output(api, args, result, output):
    """Emit one final result after registration. A failed report must not obscure a commit."""
    if output:
        try:
            api._write_json_atomic(output, result)
        except OSError:
            result['outputError'] = '写入 --output 失败，请保留本次输出。'
            if result['saved']:
                result['status'] = 'partial_success'
                result.setdefault('recovery', '页面已保存、回读并登记，请勿重发 page apply。')
    failed = result['status'] not in ('success', 'dry_run') or 'outputError' in result
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if failed:
            for key in ('error', 'registration', 'hint', 'outputError', 'recovery'):
                if result.get(key):
                    print(f'ERROR — {result[key]}' if key in ('error', 'registration', 'outputError') else result[key])
        elif args.dry_run:
            print(f'OK — Page apply dry run: {args.pagename} (rolled back)')
        else:
            print(f'OK — Page apply: {args.pagename} ({result["fieldCount"]} controls, mode {result["mode"]})')
        for key in ('savedFilePath', 'savedSnapshotPath', 'mappingPath', 'receiptPath'):
            if key in result:
                print(f'{key}: {result[key]}')
    if failed:
        raise SystemExit(1)
    return result


def handle_page(api, args):
    name = args.pagename
    if args.op == 'structure':
        from page_structure import export_structure, write_snapshot, snapshot_path_for
        from definition_operations import _key_path
        structure, snapshot = export_structure(api, name, name=getattr(args, 'name', None) or name)
        text = json.dumps(structure, ensure_ascii=False, indent=1)
        if args.output:
            out = Path(args.output).resolve()
        else:
            base = _key_path(api, 'page', name)
            out = snapshots.unique(base.with_name(name + '.edit.structure.json'))
        snap_path = snapshot_path_for(out)
        if out.exists() or snap_path.exists():
            raise api.PSAPIError('页面编辑稿或快照已存在，请使用新路径。')
        try:
            write_snapshot(snap_path, snapshot)
            snapshots.publish(out, text.encode('utf-8'))
        except OSError as exc:
            raise api.PSAPIError('无法创建页面编辑稿，已有文件未覆盖。') from exc
        print(f'Structure: {out} ({len(structure["fields"])} controls)')
        print(f'Baseline : {snap_path} (version {snapshot.get("version")})')
        return structure
    if args.op == 'apply':
        from page_structure import apply_structure, load_structure
        from definition_preview import _output_path
        project = args.project or api._active_project()
        try:
            output = _output_path(api, args)
        except (OSError, ValueError, RuntimeError):
            # Even a failure report must not replace the draft or its original snapshot.
            error = dict(pageName=name, project=project, status='failed', saved=False,
                         readbackVerified=False, registered=False, projectRegistered=False,
                         error='结果文件路径不可用或与编辑文件冲突。请为 --output 指定独立路径。')
            return _apply_output(api, args, error, None)
        try:
            if not args.file or not Path(args.file).is_file():
                raise api.PSAPIError('apply requires --file <structure.json>')
            data = load_structure(api, args.file)
            if not project:
                raise api.PSAPIError('Page 写入需要 --project 或已确认的当前工程。')
            api._require_project(project)
            result = apply_structure(api, args, data, name)
        except (api.PSAPIError, api.PSAuthError) as exc:
            result = getattr(exc, 'apply_result', None)
            if result is None:
                if not args.json:
                    raise
                # Preserve conflict comparison paths without writing raw transport diagnostics to disk.
                code = getattr(exc, 'code', None)
                unknown = getattr(exc, 'apply_unconfirmed', False)
                conflict = code in (409, 428)
                result = dict(status='unknown' if unknown else 'failed', code=code, saved=None if unknown else False,
                              readbackVerified=False, registered=False,
                              error='页面提交结果未确认。' if unknown else '页面未提交。',
                              hint=exc.hint if conflict else '请核对当前页面、原始快照和工程，勿直接重发。')
        else:
            if args.dry_run:
                result.update(status='dry_run', saved=False, readbackVerified=False, registered=False)
            else:
                result.update(status='success', saved=True, readbackVerified=True, registered=True)
                try:
                    api._insert_project_item(project, 5, [name], action=0, take_action=1)
                except (Exception, SystemExit) as exc:
                    # The insert itself may have succeeded before its verification failed.
                    result.update(status='partial_success', registered=False,
                                  registration=f'failed: {type(exc).__name__}', registrationPending=True,
                                  registrationCode=getattr(exc, 'code', None),
                                  recovery=f'页面已保存并回读。请先核对工程 {project} 的 Page 5/{name}，'
                                           '只补未完成的登记（Copy、Upgrade on、Done off），不要重发 page apply。')
        result.update(pageName=name, project=project, projectRegistered=result['registered'])
        return _apply_output(api, args, result, output)
    if args.op == 'struct':
        data = read(api, name)
        path = _save(api, 'page', name, data)
        if args.output:
            _save(api, 'page', name, data, Path(args.output).resolve())
        if args.json:
            print(json.dumps(dict(data, snapshotPath=str(path)), ensure_ascii=False, indent=2))
        else:
            api._print_page_struct(data, full=args.full)
            print(f'Snapshot: {path}')
        return data
    if args.op == 'view-code':
        data = api._api_call(ENDPOINT, dict(pageName=name, operationType='viewPeopleCode'))
        _save(api, 'page', name, data, editor_index(api, 'page', name, event='Activate'), 'code', indexed=True, event='Activate')
        file, sidecar = _save_text(api, 'page', name, data, 'code', data.get('peoplecode') or '', event='Activate')
        if args.json:
            print(json.dumps(dict(data, cachePath=str(file), snapshotPath=str(sidecar)), ensure_ascii=False, indent=2))
        else:
            print(data.get('peoplecode') or '(no Activate PeopleCode)')
            print(f'Cached: {file}\nSnapshot: {sidecar}')
        return data
    if args.op in ('add-control', 'mod-control'):
        from page_controls import write_control
        return write_control(api, args, adding=args.op == 'add-control')
    if args.op == 'find':
        payload = dict(pageName=name, operationType='findControls')
        for attr, key in [('rec', 'recName'), ('field', 'fieldName'), ('label_text', 'labelContains'), ('field_type', 'fieldType')]:
            if getattr(args, attr, None) is not None:
                payload[key] = getattr(args, attr)
        data = api._api_call(ENDPOINT, payload)
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return data
    if args.dry_run and args.op != 'delete-code':
        raise api.PSAPIError('--dry-run 仅适用于 delete-code；尚未写入。')
    project = args.project or api._active_project()
    if not project:
        raise api.PSAPIError('Page 写入需要 --project 或已确认的当前工程。')
    api._require_project(project)
    original, before = fresh_baseline(api, args)
    payload = dict(pageName=name)
    if args.op == 'create':
        if before.get('exists'):
            raise api.PSAPIError('Page 已存在；尚未创建。')
        payload['operationType'] = 'createPage'
    elif args.op == 'modify-props':
        payload['operationType'] = 'modifyPageProps'
    elif args.op == 'del-control':
        if args.pnl_fld_id is None:
            raise api.PSAPIError('del-control requires --pnl-fld-id')
        payload.update(operationType='deleteControl', pnlFldId=args.pnl_fld_id)
    elif args.op in ('modify-code', 'delete-code'):
        if args.op == 'modify-code':
            if not args.file or not Path(args.file).is_file():
                raise api.PSAPIError('modify-code requires a saved --file')
            text = Path(args.file).read_text('utf-8-sig')
            if not text.strip():
                raise api.PSAPIError('Empty PeopleCode is not deletion; use delete-code.')
            payload.update(operationType='modifyPeopleCode', peoplecode=api.json_escape(text))
        else:
            payload.update(operationType='deletePeopleCode', expectedCode=api.json_escape(original.get('peoplecode') or ''), dryRun=args.dry_run)
    else:
        raise api.PSAPIError('Unsupported Page operation')
    if args.op in ('create', 'modify-props'):
        for attr, key in [('descr', 'descr'), ('comment', 'comment'), ('pnl_type', 'pnlType'),
                          ('defer_proc', 'deferProc'), ('panel_right', 'panelRight'), ('panel_bottom', 'panelBottom')]:
            value = getattr(args, attr, None)
            if value is not None:
                payload[key] = api.json_escape(value) if key == 'comment' else value
        if args.op == 'modify-props' and len(payload) == 2:
            raise api.PSAPIError('modify-props 至少指定一个属性。')
    result = guarded_call(api, args, payload, original.get('version'))
    try:
        after = read(api, name)
        if args.op not in ('modify-code', 'delete-code') and result.get('version') != after.get('version'):
            raise ValueError('写后页面版本不符，可能存在后续并发修改')
        if args.op == 'del-control' and any(f['pnlFldId'] == args.pnl_fld_id for f in after['fields']):
            raise ValueError('目标控件仍存在')
        if args.op in ('modify-code', 'delete-code'):
            code = api._api_call(ENDPOINT, dict(pageName=name, operationType='viewPeopleCode'))
            if snapshot_version(api, code, 'pageVersionControl', 'p1:', legacy_unmarked=True) != result.get('version'):
                raise ValueError('Activate 程序版本回读不符')
            if args.op == 'modify-code' and api._peoplecode_signature(code.get('peoplecode')) != api._peoplecode_signature(text):
                raise ValueError('Activate 正文回读不一致')
            if args.op == 'modify-code':
                activate_values = _activate_values(name, result, code)
            if args.op == 'delete-code' and code.get('programExists') is not bool(args.dry_run):
                raise ValueError('Activate 存在状态不符')
        if args.op == 'modify-props':
            columns = dict(descr='DESCR', comment='DESCRLONG', pnlType='PNLTYPE', deferProc='DEFERPROC', panelRight='PANELRIGHT', panelBottom='PANELBOTTOM')
            for key, column in columns.items():
                if key in payload:
                    expected = args.comment if key == 'comment' else payload[key]
                    if after['raw'][column] != expected:
                        raise ValueError(f'{key} 回读不一致')
    except Exception as exc:
        raise api.PSAPIError(f'Page 写入请求已提交，回读未通过：{exc}；先检查现状，不重发写入。') from exc
    if not args.dry_run:
        try:
            if args.op == 'delete-code':
                item = result['projectItem']
                api._insert_project_item(project, item['objectType'], [item[f'objectValue{i}'] for i in range(1, 5)], action=1, take_action=1)
            else:
                api._insert_project_item(project, 5, [name], action=0, take_action=1)
                if args.op == 'modify-code':
                    api._insert_project_item(project, 44, activate_values, action=0, take_action=1)
        except Exception as exc:
            raise api.PSAPIError(f'Page 写入和回读已通过，工程登记失败：{exc}；仅补登记。') from exc
        _save(api, 'page', name, after)
    result.update(pageName=name, project=project, readbackVerified=True)
    if args.output:
        api._write_json_atomic(Path(args.output).resolve(), result)
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else f'OK — Page {args.op}: {name}; readback verified')
    return result
