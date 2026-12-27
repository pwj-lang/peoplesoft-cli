"""Three-way review of sparse Record/Field modify patches. Never sends a write."""
from difflib import unified_diff
import json
from pathlib import Path

import edit_snapshots as snapshots
from record_preview import _fields, _merge, _rows, FIELD_KEYS

RECORD = ('descr', 'comment', 'optTrigFlag')
FIELD = ('comment', 'objectOwnerId', 'length', 'decimalPos', 'format', 'formatLength',
         'imageFmt', 'formatFamily', 'dispFmtName', 'defCntryYr', 'imeMode', 'kbLayout',
         'fldNotUsed', 'auxFlagMask')
LABEL = ('shortName', 'longName')
ROW = (*FIELD_KEYS, 'fieldProperty')
# An edit to either half of a pair must not be combined with a competing edit to the other.
COUPLED = (('defaultRecName', 'defaultFieldName'), ('fieldProperty', 'unmappedUseEdit', 'editTable'))


def compare(kind, name, base, patch, remote):
    report = dict(kind=kind, name=name, baseVersion=base.get('version'),
                  currentVersion=remote.get('version'), changes=[], conflicts=[], readOnly=True)
    merged = {}

    def manual(path, reason):
        report['conflicts'].append(path)
        report['changes'].append(dict(path=path, status='manual', reason=reason))

    def props(prefix, keys, old, edit, new, target, groups=()):
        for key in keys:
            origin, current = old.get(key), new.get(key)
            wanted = edit.get(key, origin)
            if key == 'fieldProperty':
                origin, wanted, current = (sorted(x) if isinstance(x, list) else x
                                           for x in (origin, wanted, current))
            if type(origin) is type(wanted) is type(current) and origin == wanted == current:
                continue
            path = prefix + key
            if key not in edit or (type(wanted) is type(origin) and wanted == origin):
                status = 'remote'
            elif (key not in old or key not in new or type(origin) is not type(wanted)
                  or type(origin) is not type(current) or wanted is None):
                status = 'manual'
            elif wanted == current:
                status = 'identical'
            elif current != origin:
                status = 'conflict'
            elif any(key in group and any(old.get(k) != new.get(k) and (k not in edit or edit[k] != new.get(k))
                                         for k in group) for group in groups):
                status = 'manual'
            else:
                status = 'local'
                target[key] = edit[key]
            report['changes'].append(dict(path=path, base=origin, local=wanted, remote=current, status=status))
            if status in ('manual', 'conflict'):
                report['conflicts'].append(path)

    def named_rows(old, edit, new, collection, identity, allowed):
        def index(obj):
            return {key[0]: row for key, row in _rows(obj, collection, (identity,)).items()}
        a, b, c = map(index, (old, edit, new))
        for key in sorted(a.keys() | b.keys() | c.keys()):
            path = f'{collection}[{key}]'
            if key not in a or key not in c:
                if key in b:
                    manual(path, '新增、删除或重建的成员需要人工确认。')
                elif key in a or key in c:
                    report['changes'].append(dict(path=path, status='remote', present=key in c))
                continue
            delta = b.get(key, {})
            if set(delta) - {identity} - set(allowed):
                manual(path, '包含未支持或相互依赖的属性。')
                continue
            yield path, a[key], delta, c[key]

    if (base.get('version') is None or type(base.get('version')) is not type(remote.get('version'))
            or base.get('exists') is not True or remote.get('exists') is not True
            or base.get(kind+'VersionControl') != remote.get(kind+'VersionControl')):
        manual('$', '定义不存在或版本协议发生变化。')
    elif kind == 'record':
        if (any(obj.get(k, name) != name for obj in (base, patch, remote) for k in ('recordName', 'recName'))
                or base.get('recordType') != remote.get('recordType')):
            manual('$', 'Record 名称或定义类型发生变化。')
        for key in sorted(set(patch) - {'recordName', 'recName', 'fields', *RECORD}):
            manual(key, '该属性不参与自动合并。')
        if any(not isinstance(patch[k], str) for k in ('comment', 'descr') if k in patch):
            manual('$', '记录说明和备注必须为字符串。')
        if 'optTrigFlag' in patch and patch['optTrigFlag'] not in ('Y', 'N'):
            manual('optTrigFlag', '优化触发器仅允许 Y 或 N。')
        props('', RECORD, base, patch, remote, merged)
        allowed = (set(ROW) - {'defGuiControl'}) | {'defaultPageControl'}
        for path, a, delta, c in named_rows(base, patch, remote, 'fields', 'fieldName', allowed):
            if delta and any(a.get(k) != c.get(k) for k in ('subRecord', 'fieldType', 'length', 'decimalPos')):
                manual(path, '字段类型、长度或子记录属性已改变。')
                continue
            row = {}
            edit = dict(delta)
            if delta:
                try:
                    projected = _merge(a['fieldName'], a, delta, False)
                    if 'defaultPageControl' in delta:
                        edit['defGuiControl'] = projected['defGuiControl']
                except (KeyError, ValueError, TypeError):
                    manual(path, '字段属性无效，不能安全合并。')
                    continue
            props(path+'.', ROW, a, edit, c, row, COUPLED)
            if 'defGuiControl' in row:
                del row['defGuiControl']
                row['defaultPageControl'] = delta['defaultPageControl']
            if row:
                merged.setdefault('fields', []).append(dict(fieldName=a['fieldName'], **row))
    else:
        old, now = _fields(base), _fields(remote)
        if (set(old) != {name} or set(now) != {name}
                or any(obj.get('fieldName', name) != name for obj in (base, patch, remote))):
            manual('$', 'Field 必须定位到唯一相同的字段。')
        else:
            a, c = old[name], now[name]
            for key in sorted(set(patch) - {'fieldName', 'labels', *FIELD}):
                manual(key, '该属性不参与自动合并。')
            if any(a.get(k) != c.get(k) for k in ('fieldType', 'fieldTypeCode')):
                manual('$', '字段类型已改变。')
            props('', FIELD, a, patch, c, merged, (FIELD[2:],))
            if 'labels' in patch and not patch['labels']:
                manual('labels', '不能用空列表替代标签删除操作。')
            for path, before, delta, latest in named_rows(a, patch, c, 'labels', 'labelId', LABEL):
                row = {}
                props(path+'.', LABEL, before, delta, latest, row)
                if row:
                    merged.setdefault('labels', []).append(dict(labelId=before['labelId'], **row))
    report['status'] = 'conflict' if report['conflicts'] else 'ready' if merged else 'noChanges'
    return report, None if report['conflicts'] else merged


def prepare(api, kind, name, base, patch, latest, latest_path, output=None):
    from definition_operations import _context, snapshot_version
    snapshot_version(api, latest, kind + 'VersionControl', 'r1:' if kind == 'record' else 'f1:',
                     legacy_unmarked=True)
    try:
        report, merged = compare(kind, name, base, patch, latest)
    except (KeyError, ValueError, TypeError, AttributeError):
        report = dict(kind=kind, name=name, status='conflict', readOnly=True, conflicts=['$'],
                      baseVersion=base.get('version'), currentVersion=latest.get('version'),
                      changes=[dict(path='$', status='manual', reason='数据不完整或成员键重复。')])
        merged = None
    stem = snapshots.unique(api._artifact_dir() / f'{kind}_{name}')
    report_file = Path(output).resolve() if output else stem.with_suffix('.three-way.json')
    report.update(reportPath=str(report_file), currentSnapshotPath=str(latest_path))
    if merged:
        baseline = dict(latest, **_context(api, kind, name), artifactKind='structure')
        draft = snapshots.draft_file(api, stem.with_suffix('.merged.json'), merged, baseline)
        report.update(mergedPath=str(draft), mergedSnapshotPath=str(snapshots.sidecar(draft)))
    snapshots.publish(report_file, (json.dumps(report, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    return report


def command(api, args, kind, name):
    from definition_operations import _snapshot, _read, _save
    from definition_preview import _load, _output_path
    if not args.file or any(getattr(args, key, None) for key in ('project', 'dry_run', 'event', 'fieldname')):
        raise api.PSAPIError('merge 仅接受原始 JSON 补丁文件和可选的 --snapshot、--json、--output。')
    try:
        output = _output_path(api, args)
        if output and output.exists():
            raise ValueError('比较报告已存在，请指定新路径。')
        patch = _load(Path(args.file))
        if kind == 'field' and 'fields' in patch:
            if (set(patch) != {'fields'} or not isinstance(patch['fields'], list)
                    or len(patch['fields']) != 1 or not isinstance(patch['fields'][0], dict)):
                raise ValueError('仅支持单个精确 Field 补丁。')
            patch = patch['fields'][0]
        base = _snapshot(api, args, kind, name)
        latest = _read(api, kind, name)
        current = _save(api, kind, name, latest)
        report = prepare(api, kind, name, base, patch, latest, current, output)
    except (ValueError, OSError) as exc:
        raise api.PSAPIError(f'合并准备失败：{exc}') from exc
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"三方比较 {report['status']}  {report['baseVersion']} → {report['currentVersion']}")
        for row in report['changes']:
            print(row['status'], row['path'])
        print('报告', report['reportPath'])
        if report.get('mergedPath'):
            print('待审核合并稿', report['mergedPath'])
    if report['conflicts']:
        raise SystemExit(1)
    return report


def compare_file(api, file, base, current, field='peoplecode'):
    with Path(file).open(encoding='utf-8-sig', newline='' if field == 'sqlText' else None) as stream:
        return compare_text(api, base.get(field), stream.read(), current.get(field))


def compare_text(api, base, local, current):
    """Preserve line-oriented diffs as a separate file. Never splice programs or SQL."""
    def diff(text, title):
        return list(unified_diff((base or '').splitlines(keepends=True), (text or '').splitlines(keepends=True),
                                 fromfile='base', tofile=title))
    path = snapshots.unique(api._artifact_dir() / 'text.three-way.json')
    snapshots.publish(path, json.dumps(dict(baseToLocal=diff(local, 'local'),
                                           baseToRemote=diff(current, 'remote')), ensure_ascii=False,
                                       indent=2).encode('utf-8'))
    return '三方比较：' + str(path)
