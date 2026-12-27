"""Read-only CLI reports. Never call the write engines or refresh an editing baseline."""
import json
from pathlib import Path
import edit_snapshots as snapshots
import re

import definition_operations as definitions
import page_structure as pages
import sql_project_operations as projects


def select(api, sql, binds):
    """Only fixed metadata SELECTs are allowed. All user values must be bound."""
    if not sql.lstrip().upper().startswith('SELECT '):
        raise ValueError('仅允许读取元数据。')
    data = api._api_call('AI_EXEC_SQL.v1/', dict(sql=sql, binds=binds, maxRows=1000))
    if data.get('truncated') is not False:
        raise ValueError('元数据结果被截断，无法完成核对。')
    return [row['v'] for row in data['rows']]


def presence(api, probes):
    """Batch fixed metadata predicates and return one result per probe, including misses."""
    def query(parts, binds):
        rows = select(api, ' UNION ALL '.join(parts), binds)
        results = {int(i): int(found) for i, found in rows}
        if len(rows) != len(parts) or set(results) != set(range(len(parts))) or set(results.values()) - {0, 1}:
            raise ValueError('定义存在性核对结果不完整。')
        return [bool(results[i]) for i in range(len(parts))]

    parts, binds = [], []
    for predicate, values in probes:
        if len(binds) + len(values) > 64 or len(parts) >= 32:
            yield from query(parts, binds)
            parts, binds = [], []
        where = predicate.format(*(f':{len(binds)+i}' for i in range(1, len(values)+1)))
        binds.extend(values)
        parts.append(f'SELECT {len(parts)} AS N, CASE WHEN EXISTS (SELECT 1 FROM {where}) '
                     'THEN 1 ELSE 0 END AS FOUND FROM DUAL')
    if parts:
        yield from query(parts, binds)


def change(report, op, path, before=None, after=None):
    if op == 'modify' and before == after:
        return
    report['changes'].append(dict(op=op, path=path, before=before, after=after))


def check_baseline(report, state, baseline):
    expected = baseline.get('version')
    report['baselineVersion'] = expected
    exists = baseline.get('existed', baseline.get('exists', baseline.get('versionExists')))
    if (exists is not state['exists'] or type(expected) is not type(state.get('version'))
            or expected != state.get('version')):
        report['errors'].append('原始版本或存在状态与当前定义不同，请保留改稿并合并最新结构。')


def _load(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('目标 JSON 有重复的属性名。')
            result[key] = value
        return result

    try:
        data = json.loads(path.read_text('utf-8-sig'), object_pairs_hook=unique)
    except (json.JSONDecodeError, UnicodeError, OSError) as exc:
        raise ValueError('请提供可读取的 UTF-8 目标 JSON 文件。') from exc
    if not isinstance(data, dict):
        raise ValueError('目标 JSON 必须是对象。')
    return data


def _run(api, args, report):
    kind, name = report['kind'], report['name']
    pattern = r'[A-Z][A-Z0-9_-]*' if kind == 'project' else r'[A-Z][A-Z0-9_]*'
    if not re.fullmatch(pattern, name) or len(name) > {'record': 15, 'page': 18, 'project': 30}[kind]:
        raise ValueError('请指定有效的定义名称。')
    allowed = {'cmd', 'op', 'timeout', 'json', 'output', 'snapshot', 'dry_run'}
    allowed.update({'record': {'recname', 'file', 'delete_unlisted'},
                    'page': {'pagename', 'file', 'target', 'create', 'delete_unlisted'},
                    'project': {'projectname'}}[kind])
    extra = [k for k, v in vars(args).items() if k not in allowed and v is not None and v is not False]
    if extra:
        raise ValueError('只读命令不接受写入参数 ' + ', '.join(extra))
    if kind == 'project':
        from project_validation import validate
        state = projects.read(api, kind, name)
        original = projects._snapshot(api, args, kind, name) if args.snapshot else None
        validate(api, report, state, original)
        return

    target = getattr(args, 'target', None)
    if bool(target) == bool(args.file):
        raise ValueError('请指定一个目标 JSON 文件。')
    path = Path(target or args.file).resolve()
    data = _load(path)
    if kind == 'record':
        from record_preview import compare
        state = definitions._read(api, kind, name)
        definitions.snapshot_version(api, state, 'recordVersionControl', 'r1:', legacy_unmarked=True)
        if state.get('recordName', name) != name or type(state.get('exists')) is not bool:
            raise ValueError('Record 回读名称或存在状态异常。')
        if args.snapshot or snapshots.sidecar(path).is_file():
            try:
                baseline = definitions._snapshot(api, args, kind, name)
            except api.PSAPIError as exc:
                raise ValueError('Record 快照无效或与当前环境、账号、名称不符。') from exc
            check_baseline(report, state, baseline)
        if 'version' in data or 'versionExists' in data:
            check_baseline(report, state, data)
        if 'definitionKind' in data and any(data.get(k) != v for k, v in definitions._context(api, kind, name).items()):
            raise ValueError('Record 快照上下文与当前不符。')
        compare(api, report, state, data, args.delete_unlisted)
    else:
        from page_preview import compare
        state = pages._read(api, name)
        definitions.snapshot_version(api, state, 'pageVersionControl', 'p1:', legacy_unmarked=True)
        if state.get('pnlName', name) != name or type(state.get('exists')) is not bool:
            raise ValueError('Page 回读名称或存在状态异常。')
        if args.snapshot or pages.snapshot_path_for(path).is_file():
            try:
                baseline, _ = pages.load_snapshot(api, path, args.snapshot, name)
            except api.PSAPIError as exc:
                raise ValueError('Page 快照无效或与目标环境、账号、页面不符。') from exc
            check_baseline(report, state, baseline)
        else:
            report['warnings'].append('未提供版本快照，仅比较当前定义。实际 apply 仍需原始快照。')
        compare(api, report, state, data, path, args.create, args.delete_unlisted)


def _output_path(api, args):
    if not args.output:
        return None
    out = Path(args.output).resolve()
    protected = {Path(api.CONFIG_PATH).resolve()}
    for key in ('target', 'file', 'snapshot'):
        if getattr(args, key, None):
            path = Path(getattr(args, key)).resolve()
            protected.add(path)
            protected.update(p(path).resolve() for p in (pages.snapshot_path_for, pages.mapping_path_for,
                                                         pages.receipt_path_for))
    if (out in protected or snapshots.protected(out) or out.with_name(out.name + '.tmp').resolve() in protected
            or out.name.lower().endswith(('.structure.json', '.snapshot.json', '.map.json', '.receipt.json'))):
        raise ValueError('报告路径与输入文件、配置或快照冲突，请指定独立的 --output。')
    if out.with_name(out.name + '.tmp').exists():
        raise ValueError('报告临时路径已被占用，请指定独立的 --output。')
    return out


def _text(report):
    def display(value):
        if isinstance(value, bool):
            return '是' if value else '否'
        return json.dumps(value, ensure_ascii=False)

    print(f"{report['kind'].title()} {report['name']}  版本 {report.get('version', '—')}")
    counts = report.get('summary')
    if counts and report['kind'] == 'project':
        print(f"共 {counts['total']} 项，Copy {counts['copy']}，Delete {counts['delete']}，"
              f"CopyProp {counts['copyProp']}，已核对定义 {counts['checked']}，未核对 {counts['unchecked']}")
    elif counts:
        print(f"新增 {counts['added']}  修改 {counts['modified']}  保留 {counts['retained']}  删除 {counts['removed']}")
    for row in report['changes']:
        op, old, new = row['op'], row['before'], row['after']
        delta = (display(old) + ' → ' + display(new)) if op == 'modify' else display(old if op == 'remove' else new)
        symbol = {'add': '+', 'modify': '~', 'remove': '-'}[op]
        print(f"{symbol} {row['path']}  {delta}")
    if 'requiresAlter' in report:
        print(f"主索引变化  {display(report['primaryIndexChanged'])}    "
              f"需要 Alter  {display(report['requiresAlter'])}    需要 Build  {display(report['requiresBuild'])}")
    for key, label in (('risks', '潜在影响'), ('warnings', '提示'), ('errors', '错误')):
        for msg in report[key]:
            print(f'{label}  {msg}')
    if report['kind'] == 'project' and report['valid']:
        print('工程核对通过' if report.get('complete') else '工程仅完成部分核对')


def command(api, args):
    name = (getattr(args, {'record': 'recname', 'page': 'pagename', 'project': 'projectname'}[args.cmd]) or '').upper()
    report = dict(kind=args.cmd, name=name, readOnly=True, changes=[], risks=[], warnings=[], errors=[])
    output = None
    try:
        output = _output_path(api, args)
        _run(api, args, report)
    except ValueError as exc:
        report['errors'].append(str(exc))
    except api.PSAuthError:
        report['errors'].append('认证失败，请先运行 preflight 核对当前环境。')
    except api.PSAPIError as exc:
        code = f'（{exc.code}）' if exc.code is not None else ''
        report['errors'].append(f'读取定义或验证基线失败{code}，请检查只读权限、连接及原始快照。')
    except (KeyError, TypeError, IndexError, AttributeError, OSError, OverflowError):
        report['errors'].append('目标、快照或服务器返回的结构不完整，请核对属性和类型。')
    report['valid'] = not report['errors']
    if output:
        try:
            api._write_json_atomic(output, report)
        except OSError as exc:
            raise api.PSAPIError('写入预览报告失败，请检查 --output 路径。') from exc
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _text(report)
    if not report['valid']:
        raise SystemExit(1)
    return report
