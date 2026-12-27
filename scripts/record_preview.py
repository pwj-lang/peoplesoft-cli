"""Project a Record create/modify patch without requesting a write or running DDL."""
import re

from definition_preview import change, presence, select

FLAGS = set("""Key DuplicateOrderKey SystemMaintainedField AuditFieldAdd AlternateSearchKey
ListBoxItem DescendingKey AuditFieldChange RequiredField TranslateTableEdit AuditFieldDelete
SearchKey ReasonableDate Yes/NoTableEdit PromptTableEdit Auto-Update FromSearchField
ThroughSearchField 1/0TableEdit DisableAdvancedSearchOptions DefaultSearchField
AllowSearchEventsForPromptDialogs SearchEdit DisplayInAutocompleteWindow
EnableAutocompleteWhenUsedInSearchRecord DisableAutocompleteForThisField DoNotTraceValue PersistInMenu""".split())
CONTROLS = {'System Default': 99, 'Edit Box': 4, 'Dropdown List': 5, 'Check Box': 7, 'Radio Button': 8}
FIELD_KEYS = ('editTable', 'labelId', 'defaultRecName', 'defaultFieldName', 'unmappedUseEdit', 'defGuiControl')
CREATE_KEYS = ('recordType', 'auditRecName', 'auditOption', 'setControlField', 'relateLanguageRecord',
               'analyticDeleteRecord', 'parentRecName', 'querySecurityRecord', 'sqlTableName',
               'buildSqlNo', 'objectOwnerId')
READ_KEYS = set("""fieldCount indexCount DDLCount lastUpdate exists dependentVersions versionExists
beforeVersion version recordVersionControl recordVersion snapshotPath environment baseUrl node username
definitionKind definitionName artifactKind _snapshotSha256 draftPath draftSnapshotPath""".split())
PLATFORMS = {x + 'Platform' for x in ('SQLBase', 'DB2', 'Oracle', 'Informix', 'DB2Unix',
                                      'AllBase', 'Sybase', 'SqlServer', 'DB2/400')}
DATES = {'date', 'time', 'datetime'}


def _rows(data, key, ids):
    rows = data.get(key, [])
    if not isinstance(rows, list):
        raise ValueError(f'{key} 必须是数组。')
    index = {}
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ids):
            raise ValueError(f'{key} 缺少完整的 {", ".join(ids)}。')
        identity = tuple(row[k] for k in ids)
        if not identity[0].strip() or identity in index:
            raise ValueError(f'{key} 有空键或重复键 {identity}。')
        index[identity] = row
    return index


def _fields(data):
    return {key[0]: row for key, row in _rows(data, 'fields', ('fieldName',)).items()}


def _properties(row):
    values = row.get('fieldProperty', [])
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise ValueError(f"{row['fieldName']} 的 fieldProperty 必须是字符串数组。")
    return set(values)


# Keep in step with RecordUseEdit.ValidateFieldProperty in the metadata package.
NUMERIC = {'number', 'signed number'}
EDIT_TYPES = NUMERIC | {'character'}
SCALAR = EDIT_TYPES | DATES
KEY_TYPES = SCALAR | {'imageReference'}
SEARCH = {'SearchKey', 'AlternateSearchKey'}
KEY_FLAGS = {
    'Key', 'DuplicateOrderKey', 'DescendingKey', 'SearchEdit', 'ListBoxItem', 'DefaultSearchField',
    'FromSearchField', 'ThroughSearchField', 'DisableAdvancedSearchOptions',
    'AllowSearchEventsForPromptDialogs', 'AuditFieldAdd', 'AuditFieldChange', 'AuditFieldDelete',
} | SEARCH
TABLE_EDITS = {'Yes/NoTableEdit', '1/0TableEdit', 'PromptTableEdit', 'TranslateTableEdit'}
TYPES = {
    '1/0TableEdit': NUMERIC, 'Yes/NoTableEdit': {'character'}, 'TranslateTableEdit': {'character'},
    'PromptTableEdit': EDIT_TYPES, 'ReasonableDate': {'date'}, 'Auto-Update': DATES,
    'RequiredField': SCALAR, 'DisplayInAutocompleteWindow': SCALAR,
    'EnableAutocompleteWhenUsedInSearchRecord': {'character'},
    'DoNotTraceValue': KEY_TYPES | {'long character'},
    **{prop: KEY_TYPES for prop in KEY_FLAGS},
}
REQUIRES = {
    'SearchKey': {'Key'}, 'SearchEdit': {'SearchKey'}, 'DescendingKey': SEARCH | {'Key'},
    'DefaultSearchField': SEARCH, 'EnableAutocompleteWhenUsedInSearchRecord': SEARCH,
    'DisplayInAutocompleteWindow': {'ListBoxItem'}, 'PersistInMenu': {'ListBoxItem'},
}


def _validate_properties(name, row, props):
    # Validate the effective row even if the patch changes only the prompt or control.
    if props - FLAGS:
        raise ValueError(f'{name} 包含不支持的属性 {sorted(props - FLAGS)}。')
    kind = row.get('fieldType')
    for flag in sorted(props):
        allowed = TYPES.get(flag)
        if allowed and kind is not None and kind not in allowed:
            raise ValueError(f'{name}.{flag} 不适用于 {kind}，允许的类型为 {", ".join(sorted(allowed))}。')
        required = REQUIRES.get(flag)
        if required and not required.intersection(props):
            raise ValueError(f'{name}.{flag} 需要 {"/".join(sorted(required))}。')
    if len(props & TABLE_EDITS) > 1:
        raise ValueError(f'{name} 的 Table Edit 属性互斥。')
    if {'FromSearchField', 'ThroughSearchField'} <= props:
        raise ValueError(f'{name} 的 From 和 Through 搜索属性互斥。')
    if 'EnableAutocompleteWhenUsedInSearchRecord' in props and row.get('defGuiControl', 99) not in (4, 99):
        raise ValueError(f'{name}.EnableAutocompleteWhenUsedInSearchRecord 需要 Edit Box 或 System Default。')
    if 'DisableAutocompleteForThisField' in props and not row.get('editTable', '').strip():
        raise ValueError(f'{name}.DisableAutocompleteForThisField 需要指定 editTable。')
    if 'DisplayInAutocompleteWindow' in props and props & SEARCH:
        raise ValueError(f'{name}.DisplayInAutocompleteWindow 与 SearchKey、AlternateSearchKey 互斥。')


def _merge(name, base, patch, creating):
    readonly = {'setControlField', 'events', 'fieldType', 'length', 'decimalPos', 'subRecFields',
                'lastUpdate', 'useEdit', 'useEdit2', 'subRecord'}
    unknown = set(patch) - readonly - set(FIELD_KEYS) - {'fieldName', 'fieldProperty', 'insertBefore', 'defaultPageControl'}
    if unknown:
        raise ValueError(f'{name} 包含不支持的字段属性 {sorted(unknown)}。')
    sub = patch.get('subRecord', base.get('subRecord', 'N'))
    if sub not in ('N', 'Y') or (not creating and sub != base.get('subRecord', 'N')):
        raise ValueError(f'{name} 不能通过 modify 增加或转换子记录引用。')
    for key in ('fieldType', 'length', 'decimalPos', 'setControlField', 'defGuiControl', 'subRecFields'):
        if key in patch and patch[key] != base.get(key) and not (creating and key == 'setControlField'):
            raise ValueError(f'{name}.{key} 不能直接写入，请使用对应的 Field、子记录或 defaultPageControl 参数。')
    row = dict(base, fieldName=name, subRecord=sub)
    if creating and 'setControlField' in patch:
        row['setControlField'] = patch['setControlField']
    if 'defaultPageControl' in patch:
        control = str(patch['defaultPageControl'])
        if control not in CONTROLS and not control.isdigit():
            raise ValueError(f'{name} 的 defaultPageControl 无效。')
        row['defGuiControl'] = int(CONTROLS.get(control, control))
    for key in FIELD_KEYS[:-1]:
        if key not in patch:
            continue
        value = patch[key]
        if key == 'unmappedUseEdit':
            if type(value) is not int or value & ~sum(1 << n for n in (16, 17, 22, 25, 26, 31)):
                raise ValueError(f'{name}.unmappedUseEdit 含无效位。')
        elif not isinstance(value, str):
            raise ValueError(f'{name}.{key} 必须是字符串。')
        row[key] = value
    props = _properties(patch) if 'fieldProperty' in patch else _properties(base)
    if sub == 'Y' and (props or (not creating and any(base.get(k) != row.get(k) for k in FIELD_KEYS))):
        raise ValueError(f'{name} 是子记录引用，不能在父记录修改字段属性。')
    if 'fieldProperty' in patch and len(props) != len(patch['fieldProperty']):
        raise ValueError(f'{name} 的 fieldProperty 有重复属性。')
    _validate_properties(name, row, props)
    row['fieldProperty'] = sorted(props)
    return row


def _index(report, api, state, old, rows, order, primary, physical):
    if not physical or (not state['exists'] and report['recordType'] == 7):
        return False
    # PSRECFIELDDB contains the actual keys inherited from nested subrecords.
    inherited = {}
    if state['exists'] and any(f.get('subRecord') == 'Y' for f in old.values()):
        sql = 'SELECT FIELDNAME, USEEDIT FROM PSRECFIELDDB WHERE RECNAME=:1 AND MOD(USEEDIT,4)>0 ORDER BY FIELDNUM'
        inherited = {n: int(bits) for n, bits in select(api, sql, [report['name']]) if n not in old}
    keys = {}
    unique = True
    for name in order:
        row = rows[name]
        if row.get('subRecord') == 'Y':
            for child in row.get('subRecFields', []):
                bits = inherited.pop(child['fieldName'], 0)
                if bits:
                    keys[child['fieldName']] = 0 if bits & 64 else 1
                    unique &= not bool(bits & 2)
            continue
        props = _properties(row)
        if 'Key' in props or (state['exists'] and 'DuplicateOrderKey' in props):
            keys[name] = 0 if 'DescendingKey' in props else 1
            unique &= 'DuplicateOrderKey' not in props
    removed_children = {f['fieldName'] for n in old.keys() - rows.keys() for f in old[n].get('subRecFields', [])}
    if inherited.keys() - removed_children:
        raise ValueError('无法定位嵌套子记录的全部索引键，请核对展开字段。')
    previous = primary.get('indexFields', [])
    sequence = list(keys)
    if primary.get('custKeyOrder') == 1:
        kept = [r['fieldName'] for r in previous if r['fieldName'] in keys]
        sequence = kept + [name for name in sequence if name not in kept]
    before = dict(fields=previous, unique=bool(primary['uniqueFlag'])) if primary else None
    after = dict(fields=[dict(fieldName=n, ascDesc=keys[n]) for n in sequence], unique=unique) if keys else None
    change(report, 'modify', 'primaryIndex', before, after)
    return before != after


def _header(report, state, patch):
    creating = not state['exists']
    allowed = {'recordName', 'recName', 'fields', 'descr', 'comment', 'optTrigFlag', 'tableSpace', 'indexes'}
    unknown = set(patch) - allowed - set(CREATE_KEYS) - READ_KEYS
    if unknown:
        raise ValueError(f'不支持的 Record 参数 {sorted(unknown)}。')
    if patch.get('optTrigFlag', 'N') not in ('Y', 'N'):
        raise ValueError('optTrigFlag 只接受 Y 或 N。')
    for key in ('descr', 'comment', 'optTrigFlag', *CREATE_KEYS):
        if key not in patch or state.get(key) == patch[key]:
            continue
        if not creating and key in CREATE_KEYS:
            raise ValueError(f'{key} 不能通过 record modify 修改。')
        if key in ('descr', 'comment') and not isinstance(patch[key], str):
            raise ValueError(f'{key} 必须是字符串。')
        change(report, 'modify', key, state.get(key), patch[key])
    for group, ids, writable in (('tableSpace', ('spaceName', 'dbName'), {'tempTblInstance'}),
                                 ('indexes', ('indexId',), PLATFORMS)):
        if creating:
            if group in patch and patch[group]:
                change(report, 'add', group, after=patch[group])
            continue
        current = _rows(state, group, ids)
        for identity, row in _rows(patch, group, ids).items():
            base = current.get(identity)
            if base is None:
                raise ValueError(f'{group} 未找到已有键 {identity}。')
            for key in sorted(set(row) - set(ids)):
                if base.get(key) == row[key] and key in base:
                    continue
                if key not in writable:
                    raise ValueError(f'{group}.{key} 不能直接修改。')
                if (key in PLATFORMS and (type(row[key]) is not int or row[key] not in (0, 1))
                        or key == 'tempTblInstance' and row[key] not in ('Y', 'N')):
                    raise ValueError(f'{group}.{key} 值无效。')
                change(report, 'modify', f'{group}[{",".join(identity)}].{key}', base.get(key), row[key])


def _physical(api, report, state, needed):
    report.update(requiresBuild=False, requiresAlter=False)
    if not needed:
        return
    table = state.get('sqlTableName') or 'PS_' + report['name']
    query = "SELECT COUNT(*) FROM ALL_TABLES WHERE OWNER=SYS_CONTEXT('USERENV','CURRENT_SCHEMA') AND TABLE_NAME=:1"
    rows = select(api, query, [table.upper()])
    exists = int(rows[0][0]) > 0
    report.update(physicalTableExists=exists, requiresBuild=not exists, requiresAlter=exists)
    if exists and not state['exists']:
        report['risks'].append('同名物理表已存在，需先核对表结构和数据。')
    if exists and report['recordType'] == 7:
        report['risks'].append('临时表需另行核对实例，存在实例时禁止仅 Alter 基表。')


def compare(api, report, state, patch, delete_unlisted=False):
    name, creating = report['name'], not state['exists']
    if any(patch.get(k, name) != name for k in ('recordName', 'recName')):
        raise ValueError('目标 JSON 的 Record 名称与命令不符。')
    record_type = state.get('recordType') if not creating else patch.get('recordType')
    if type(record_type) is not int:
        raise ValueError('缺少有效的 recordType。')
    physical = record_type in (0, 7)
    report.update(version=state.get('version'), exists=not creating, recordType=record_type,
                  mode='create' if creating else 'full' if delete_unlisted else 'patch')
    if creating and (patch.get('recName') != name or not patch.get('fields')):
        raise ValueError('新建 Record 需要 recName 和至少一个字段。')
    if creating and physical and (not isinstance(patch.get('tableSpace'), list) or not patch['tableSpace']
                                  or any(not isinstance(r, dict) or not r.get('spaceName') for r in patch['tableSpace'])):
        raise ValueError('新建实体表需要 tableSpace。')
    if creating and bool(patch.get('auditRecName')) != bool(patch.get('auditOption')):
        raise ValueError('新建时 auditRecName 与 auditOption 需要成对设置。')
    if delete_unlisted and (creating or 'fields' not in patch):
        raise ValueError('--delete-unlisted 只适用于已有 Record 且须显式提供 fields。')
    if not creating and not isinstance(state.get('fields'), list):
        raise ValueError('缺少完整的当前 Record 字段。')
    _header(report, state, patch)
    old, edits = _fields(state), _fields(patch)
    if not creating and ('recordVersionControl' in patch or delete_unlisted):
        if [n for n in edits if n in old] != [n for n in old if n in edits]:
            report['errors'].append('已有字段顺序与目标不同，record modify 无法移动已有字段。')
    if state.get('fieldCount', len(old)) != len(old):
        raise ValueError('当前字段数与回读明细不一致。')
    added = [n for n in edits if n not in old]
    removed = [n for n in old if n not in edits] if delete_unlisted else []
    inherited = {child['fieldName'] for f in old.values() for child in f.get('subRecFields', [])}
    if inherited.intersection(added):
        raise ValueError('字段来自子记录，请修改所属定义 ' + ', '.join(sorted(inherited.intersection(added))))
    if any(not re.fullmatch(r'[A-Z][A-Z0-9_]{0,17}', n) for n in edits):
        raise ValueError('无效的 fieldName，请使用大写 Field 名。')
    references = [n for n in added if edits[n].get('subRecord') != 'Y']
    resolved = {}
    for offset in range(0, len(references), 50):
        response = api._api_call('AI_OPER_FIELD_DEFN.v1/', references[offset:offset+50])
        resolved.update({f['fieldName']: f for f in response['fields']})
    if set(references) - resolved.keys():
        raise ValueError('缺少全局 Field ' + ', '.join(sorted(set(references) - resolved.keys())))
    order = list(old)
    rows = dict(old)
    modified = 0
    nullable = False
    for n, patch_row in edits.items():
        base = old[n] if n in old else {k: resolved[n][k] for k in ('fieldType', 'length', 'decimalPos')
                                        if k in resolved.get(n, {})}
        if n in added and patch_row.get('subRecord') == 'Y':
            if not creating:
                raise ValueError('modify 无法追加子记录引用。')
            sub = api._api_call('AI_OPER_RECORD_DEFN.v1/', dict(operationType='struct', recordName=n))
            if not sub.get('exists') or sub.get('recordType') != 3:
                raise ValueError(f'{n} 不是已有的子记录。')
        # A live preview needs authoritative types. Offline three-way comparisons can
        # also call _merge on older sparse snapshots which did not carry fieldType.
        if patch_row.get('subRecord', base.get('subRecord')) != 'Y' and not base.get('fieldType'):
            raise ValueError(f'{n} 缺少 Field 类型，无法核对字段属性。')
        row = _merge(n, base, patch_row, creating)
        rows[n] = row
        props, was = _properties(row), _properties(base)
        if 'insertBefore' in patch_row:
            anchor = patch_row['insertBefore']
            if creating or n in old or anchor not in old or anchor in removed:
                raise ValueError(f'{n}.insertBefore 仅可将新增字段插入已存在且保留的字段之前。')
            order.insert(order.index(anchor), n)
        elif n not in old:
            order.append(n)
        if n not in old:
            change(report, 'add', n, after=dict(row, position=order.index(n) + 1))
        else:
            start = len(report['changes'])
            for flag in sorted(props ^ was):
                change(report, 'modify', f'{n}.{flag}', 'Y' if flag in was else 'N', 'Y' if flag in props else 'N')
            for key in FIELD_KEYS:
                change(report, 'modify', f'{n}.{key}', base.get(key), row.get(key))
            modified += int(len(report['changes']) != start)
        if 'RequiredField' in (props ^ was):
            nullable |= row.get('fieldType') in DATES
            if 'RequiredField' in props and not creating:
                if (physical and n in added and row.get('fieldType') in DATES
                        and not row.get('defaultFieldName') and not row.get('defaultRecName')):
                    report['risks'].append(f'{n} 是新增必填日期或时间字段，原表有数据时需要默认值或 alterValues 回填。')
                else:
                    report['risks'].append(f'{n} 设为必填，请核对已有数据、默认值及回填需求。')
    xlat = [n for n in edits if 'TranslateTableEdit' in rows[n]['fieldProperty']]
    probes = [('PSXLATDEFN WHERE FIELDNAME={}', [n]) for n in xlat]
    for n, found in zip(xlat, presence(api, probes)):
        if not found:
            raise ValueError(f'{n}.TranslateTableEdit 需要已有 XLAT 定义。')
    for n in removed:
        row = rows.pop(n)
        order.remove(n)
        change(report, 'remove', n, before=dict(fieldProperty=sorted(_properties(row)), position=list(old).index(n)+1))
    if removed:
        risk = '删除字段可能移除关联程序。'
        if physical:
            risk += '后续 Alter 可能丢失列数据。'
        report['risks'].append(risk + '请逐个核对 delete-field --dry-run。')
        report['warnings'].append('record modify 保留未列字段，删除预览需另行执行 delete-field。')
    if state.get('recordType') == 3 and (added or removed or modified):
        report['risks'].append('子记录变更可能影响引用它的父记录，请另查展开字段和物理表。')
    primary = next((i for i in state.get('indexes', []) if i['indexId'] == '_'), {})
    index_changed = _index(report, api, state, old, rows, order, primary, physical)
    report['primaryIndexChanged'] = index_changed or any(c['path'].startswith('indexes[_].') for c in report['changes'])
    if index_changed and not creating:
        report['risks'].append('主索引键、顺序或唯一性变化，请核对现有数据和索引重建。')
    report['summary'] = dict(added=len(added), modified=modified, retained=len(old)-modified-len(removed),
                             removed=len(removed))
    table_state = dict(state, sqlTableName=patch.get('sqlTableName', state.get('sqlTableName')))
    _physical(api, report, table_state, physical and (added or removed or nullable or index_changed))
