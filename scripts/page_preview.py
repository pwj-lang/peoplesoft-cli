"""Compare portable page structures by resolved native control ID."""
import page_structure as pages
from definition_preview import change, presence

APPLY_TYPES = {4, 5, 12, 2, 19, 23, 27}


def _columns(row, managed, label):
    if not isinstance(row, dict) or any(isinstance(v, (list, dict)) for v in row.values()):
        raise ValueError(f'{label} 必须是列名与标量值组成的对象。')
    bad = [key for key in row if key.upper() in managed or key.upper() != key]
    if bad:
        raise ValueError(f'{label} 有系统维护列或非大写列 {bad}。')


def _check(api, data):
    if not isinstance(data.get('fields'), list) or len(data['fields']) > 500:
        raise ValueError('Page 需要 fields 数组，最多 500 个控件。')
    _columns(data.get('page', {}), pages.PAGE_MANAGED, 'page')
    for field in data['fields']:
        if (not isinstance(field, dict) or not isinstance(field.get('id'), str)
                or not 1 <= len(field['id'].strip()) <= 64):
            raise ValueError('控件需要长度为 1 到 64 的字符串 id。')
        if 'pnlFldId' in field and (type(field['pnlFldId']) is not int or field['pnlFldId'] <= 0):
            raise ValueError(f"控件 {field['id']} 的 pnlFldId 必须为正整数。")
        _columns(field.get('raw'), pages.FIELD_MANAGED, 'raw')
        if 'FIELDTYPE' not in field['raw']:
            raise ValueError(f"控件 {field['id']} 缺少 raw.FIELDTYPE。")
        for name in ('ext', 'cntrldata'):
            if name in field:
                _columns(field[name], pages.BTN_MANAGED, name)
        if not isinstance(field.get('btndata', []), list):
            raise ValueError('btndata 必须是数组。')
        for button in field.get('btndata', []):
            _columns(button, pages.BTN_MANAGED, 'btndata')
    try:
        pages._validate_file(api, data)
    except api.PSAPIError as exc:
        raise ValueError(exc.detail) from exc


def _describe(field, position):
    raw = field['raw']
    attrs = ('FIELDTYPE', 'PNLFIELDNAME', 'RECNAME', 'FIELDNAME', 'OCCURSLEVEL', 'LBLTEXT')
    return dict(id=field['id'], position=position, **{k: raw[k] for k in attrs if raw.get(k) not in (None, '')})


def _delta(report, prefix, before, patch):
    for key in sorted(patch):
        if not pages._same(before.get(key), patch[key]):
            change(report, 'modify', f'{prefix}.{key}', before.get(key), patch[key])


def _binding(raw, pos, count, references, unsupported):
    kind = int(raw['FIELDTYPE'])
    if kind not in APPLY_TYPES:
        unsupported.add(kind)
        return
    rec, field = raw.get('RECNAME'), raw.get('FIELDNAME')
    if int(raw.get('OCCURSLEVEL') or 0) not in range(4):
        raise ValueError(f'第 {pos} 个控件的 OCCURSLEVEL 超出范围。')
    assoc = int(raw.get('ASSOCFIELDNUM') or 0)
    if assoc and (assoc == pos or not 1 <= assoc <= count):
        raise ValueError(f'第 {pos} 个控件的 ASSOCFIELDNUM 必须引用另一个控件。')
    if kind in (2, 4, 5, 12):
        if not rec or not field:
            raise ValueError(f'第 {pos} 个控件需要 RECNAME 和 FIELDNAME。')
        references.add((rec, field))
    elif kind == 19 and (not rec or int(raw.get('GRDCOLUMNCOUNT') or 0) < 1):
        raise ValueError(f'第 {pos} 个 Grid 需要 RECNAME 和正数 GRDCOLUMNCOUNT。')
    elif kind == 23 and (rec or field):
        raise ValueError(f'第 {pos} 个水平线控件不能绑定记录或字段。')
    elif rec:
        references.add((rec,))


def compare(api, report, state, data, path, create, delete_unlisted):
    name = report['name']
    report.update(exists=state['exists'], version=state.get('version'), mode='create' if create else 'sync')
    if data.get('pageName', name) != name:
        raise ValueError('目标文件的 pageName 与命令不符。')
    if state['exists'] == create:
        raise ValueError('目标页面已存在，不能使用 --create。' if create else '目标页面不存在，新建预览请加 --create。')
    _check(api, data)
    try:
        fields = pages.resolve_fields(api, data, name, path, create)
    except api.PSAPIError as exc:
        if pages.mapping_path_for(path).is_file():
            raise ValueError('控件映射或其环境上下文无效，请核对原始映射和控件 ID。') from exc
        raise ValueError(exc.detail) from exc
    if not create and (not isinstance(state.get('fields'), list) or not isinstance(state.get('raw'), dict)):
        raise ValueError('未收到当前页面的完整结构。')
    base = {'page': {}, 'fields': []} if create else pages.structure_from_read(state, name, name)
    previous = {f['pnlFldId']: f for f in base['fields']}
    ids = [f['pnlFldId'] for f in fields if 'pnlFldId' in f]
    if len(ids) != len(set(ids)) or len(previous) != len(base['fields']):
        raise ValueError('存在重复的 pnlFldId，请核对映射文件与控件。')
    unknown = set(ids) - previous.keys()
    if unknown:
        raise ValueError(f'目标页中不存在控件 {sorted(unknown)}，新增控件须声明 new=true。')
    missing = previous.keys() - set(ids)
    positions = {fid: i for i, fid in enumerate(previous, 1)}
    # Compare relative order of surviving controls. Inserting one must not mark all later controls as moved.
    rank = {fid: i for i, fid in enumerate(fid for fid in previous if fid not in missing)}
    _delta(report, 'page', base['page'], data.get('page', {}))
    modified = moved = seen = 0
    references, unsupported = set(), set()
    for pos, field in enumerate(fields, 1):
        fid = field.get('pnlFldId')
        old = previous.get(fid)
        prefix = f'controls[{fid}]' if old else f"controls[new={field['id']}]"
        if not old:
            change(report, 'add', prefix, after=_describe(field, pos))
            _binding(field['raw'], pos, len(fields), references, unsupported)
            continue
        start = len(report['changes'])
        if rank[fid] != seen and positions[fid] != pos:
            change(report, 'modify', prefix + '.position', positions[fid], pos)
            moved += 1
        seen += 1
        for key in ('raw', 'ext', 'cntrldata'):
            if key in field:
                _delta(report, prefix + '.' + key, old.get(key, {}), field[key])
        if 'btndata' in field:
            buttons = pages._strip_refs('btndata', old.get('btndata', []))
            change(report, 'modify', prefix + '.btndata', buttons, field['btndata'])
        edited = start != len(report['changes'])
        modified += int(edited)
        if edited or ((positions[fid] != pos or missing) and old['raw'].get('ASSOCFIELDNUM')):
            _binding(field['raw'], pos, len(fields), references, unsupported)
        elif int(field['raw']['FIELDTYPE']) not in APPLY_TYPES:
            unsupported.add(int(field['raw']['FIELDTYPE']))
    if missing:
        report['unlisted'] = sorted(missing)
        if delete_unlisted:
            for fid in sorted(missing):
                change(report, 'remove', f'controls[{fid}]', before=_describe(previous[fid], positions[fid]))
            report['risks'].append('未列控件及附属行将删除，请核对关联控件、按钮和程序引用。')
        else:
            report['errors'].append(f'未列出已有控件 {sorted(missing)}。apply 会拒绝同步，确认删除意图后再用 --delete-unlisted 预览。')
    if moved or missing or len(fields) != len(ids):
        report['warnings'].append('控件编号将按目标顺序重排，请检查 ASSOCFIELDNUM、Grid 和滚动区。')
    if unsupported:
        items = report['errors'] if report['changes'] else report['warnings']
        items.append(f'当前 apply 不支持 FIELDTYPE {sorted(unsupported)}，可比较结构，无法整页回放。')
    refs = sorted(references)
    probes = [('PSRECFIELD WHERE RECNAME={} AND FIELDNAME={}' if len(ref) == 2
               else 'PSRECDEFN WHERE RECNAME={}', ref) for ref in refs]
    for ref, found in zip(refs, presence(api, probes)):
        if not found:
            report['errors'].append('未找到控件引用的记录或直接字段 ' + '.'.join(ref))
    report['summary'] = dict(added=len(fields)-len(ids), modified=modified, moved=moved,
                             retained=len(ids)-modified, removed=len(missing) if delete_unlisted else 0,
                             blocked=len(missing) if not delete_unlisted else 0)
