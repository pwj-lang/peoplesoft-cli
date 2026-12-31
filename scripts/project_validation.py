"""Check native Project keys, migration flags and their source-side definitions."""
from collections import Counter
from datetime import date

from definition_preview import change, check_baseline, presence
from sql_project_operations import read

# The number at the left is OBJECTTYPE. The tuple contains native OBJECTIDs, not type numbers.
TABLES = {
    0: ((1,), 'PSRECDEFN', 'RECNAME'),
    2: ((6,), 'PSDBFIELD', 'FIELDNAME'),
    4: ((6, 22, 21), 'PSXLATITEM', "FIELDNAME FIELDVALUE TO_CHAR(EFFDT,'YYYY-MM-DD')"),
    5: ((9,), 'PSPNLDEFN', 'PNLNAME'),
    6: ((3,), 'PSMENUDEFN', 'MENUNAME'),
    7: ((10, 39), 'PSPNLGRPDEFN', 'PNLGRPNAME MARKET'),
    19: ((32,), 'PSROLEDEFN', 'ROLENAME'),
    25: ((48, 49), 'PSMSGCATDEFN', 'TO_CHAR(MESSAGE_SET_NBR) TO_CHAR(MESSAGE_NBR)'),
    30: ((65, 81), 'PSSQLDEFN', 'SQLID SQLTYPE'),
    32: ((74,), 'PSBCDEFN', 'BCNAME'),
    33: ((66,), 'PSAEAPPLDEFN', 'AE_APPLID'),
    34: ((66, 77), 'PSAESECTDEFN', 'AE_APPLID AE_SECTION'),
    50: ((94,), 'PSSTYLSHEETDEFN', 'STYLESHEETNAME'),
    53: ((89,), 'PSCLASSDEFN', 'CLASSID'),
    55: ((99, 100, 101), 'PSPRSMDEFN', 'PORTAL_NAME PORTAL_REFTYPE PORTAL_OBJNAME'),
    57: ((104, 116, 117), 'PSPACKAGEDEFN', 'PACKAGEID PACKAGEROOT QUALIFYPATH'),
    79: ((138,), 'PSSERVICE', 'IB_SERVICENAME'),
    80: ((139,), 'PSOPERATION', 'IB_OPERATIONNAME'),
    81: ((139, 140), 'PSOPRHDLR', 'IB_OPERATIONNAME HANDLERNAME'),
    82: ((139, 141), 'PSOPRVERDFN', 'IB_OPERATIONNAME VERSIONNAME'),
    83: ((142, 21), 'PSIBRTNGDEFN', "ROUTINGDEFNNAME TO_CHAR(EFFDT,'YYYY-MM-DD')"),
}
SUBKEYS = {
    (0, 2): ((1, 2), 'PSRECFIELD', 'RECNAME FIELDNAME'),
    (2, 2): ((6, 102), 'PSDBFLDLABL', 'FIELDNAME LABEL_ID'),
}
PROGRAMS = {8: (1, 2, 12), 9: (3, 4, 5, 12), 42: (74, 12), 44: (9, 12),
            46: (10, 39, 12), 47: (10, 39, 1, 12), 48: (10, 39, 1, 2)}
FLAGS = ('upgradeAction', 'takeAction', 'copyDone')


def _program(ids, values):
    conditions = ['PROGSEQ=0']
    for i, oid in enumerate(ids, 1):
        conditions.append(f'OBJECTID{i}={oid} AND OBJECTVALUE{i}={{}}')
    if len(ids) < 7:
        conditions.append(f'OBJECTID{len(ids)+1}=0')
    return ('PSPCMPROG WHERE ' + ' AND '.join(conditions), values)


# A Project stores CONTTYPE in value 2. The name alone is not unique across
# an Image, HTML and the companion content of a free-form stylesheet.
CONTENT = {49: ((91, 95), '1'), 51: ((90, 95), '4')}


def _svg_export_risk(name):
    return ("PSCONTDEFN D JOIN PSCONTENTLANG L ON L.CONTNAME=D.CONTNAME "
            "AND L.CONTTYPE=D.CONTTYPE AND L.ALTCONTNUM=D.ALTCONTNUM "
            "WHERE D.CONTNAME={} AND D.CONTTYPE=1 AND D.ALTCONTNUM=1 "
            "AND D.CONTSTYLE=900 AND LOWER(D.CONTFMT)='svg'", (name,))


def _probes(kind, ids, values):
    size = len(values)
    if kind == 58:
        if size < 2:
            raise ValueError('应用类缺少包名或类名')
        expected = (104, 105, 106)[:size-1] + (107,)
        root, *path, name = values
        checks = [('PSAPPCLASSDEFN WHERE PACKAGEROOT={} AND QUALIFYPATH={} AND APPCLASSID={}',
                   (root, ':'.join(path) or ':', name)),
                  _program(expected + (12,), values + ('OnExecute',))]
    elif kind == 43:
        expected = (66, 77, 78, 12)
        if size != 4 or len(values[1]) != 30 or values[3] != 'OnExecute':
            raise ValueError('AE 程序需要完整节复合键、步骤名及 OnExecute')
        root, composite, step, event = values
        section, market = composite[:8].rstrip(), composite[8:11].rstrip()
        db, effdt = composite[11:20].rstrip(), composite[20:]
        if not (section and market and db) or date.fromisoformat(effdt).isoformat() != effdt:
            raise ValueError('AE 程序的节、市场、数据库或生效日无效')
        checks = [_program((66, 77, 39, 20, 21, 78, 12),
                           (root, section, market, db, effdt, step, event))]
    elif kind in PROGRAMS:
        expected = PROGRAMS[kind]
        if kind == 48:
            if size != 4 or len(values[3]) <= 18:
                raise ValueError('Component Field 程序缺少 Field 和 Event 复合键')
            checks = [_program(expected + (12,), values[:3] + (values[3][:18].rstrip(), values[3][18:]))]
        else:
            checks = [_program(expected, values)]
    elif kind in CONTENT:
        expected, content_type = CONTENT[kind]
        if size != 2 or values[1] != content_type:
            raise ValueError(f'ObjectValue2 应为内容类型 {content_type}')
        checks = [('PSCONTDEFN WHERE CONTNAME={} AND CONTTYPE={} AND ALTCONTNUM=1', values)]
    elif kind in TABLES:
        expected, table, columns = SUBKEYS.get((kind, size), TABLES[kind])
        condition = ' AND '.join(f'{key}={{}}' for key in columns.split())
        checks = [(f'{table} WHERE {condition}', values)]
        if kind == 30:
            checks.append((f'PSSQLTEXTDEFN WHERE {condition}', values))
    else:
        return []
    if ids != expected:
        raise ValueError(f'ObjectID 应为 {expected}，实际为 {ids}')
    return checks


def _parse(api, row):
    kind = row.get('objectType')
    ids = tuple(row.get(f'objectId{i}') for i in range(1, 5))
    raw = tuple(row.get(f'objectValue{i}') for i in range(1, 5))
    if any(type(v) is not int or v < 0 for v in (kind, *ids)) or not all(isinstance(v, str) for v in raw):
        raise ValueError('需要类型和四组完整的原生 ID/Value')
    key = api._project_item_key(row)
    # ID 50 holds the optional message-set description. Keep the full row for
    # snapshot comparison, but identify the message by its two numeric keys.
    if kind == 25 and ids == (48, 49, 50, 0) and not key[4][1]:
        key = key[:3]
    size = sum(bool(value) for _, value in key[1:])
    if not size or any((i <= size) != bool(value) or bool(oid) != bool(value)
                       for i, (oid, value) in enumerate(key[1:], 1)):
        raise ValueError('键值中间缺项或未用位置的 ID/Value 不为空')
    values = tuple(v for _, v in key[1:size+1])
    for flag, limit in zip(FLAGS, (3, 1, 1)):
        if type(row.get(flag)) is not int or not 0 <= row[flag] <= limit:
            raise ValueError(f'{flag} 无效')
    return kind, ids[:size], values


def _label(kind, values):
    return f'{kind} / ' + ' / '.join(values)


def _compare_baseline(api, report, state, original):
    check_baseline(report, state, original)
    def rows(data):
        result = {api._project_item_key(r): {k: r[k] for k in FLAGS} for r in data['items']}
        if len(result) != len(data['items']):
            raise ValueError('工程中存在重复完整键。')
        return result

    before, after = rows(original), rows(state)
    for key in sorted(before.keys() | after.keys()):
        op = 'add' if key not in before else 'remove' if key not in after else 'modify'
        change(report, op, _label(key[0], [f'{i}={v}' for i, v in key[1:] if i]), before.get(key), after.get(key))
    if report['changes']:
        report['errors'].append('工程成员或迁移标记与基线不一致。')


def validate(api, report, state, original=None):
    report.update(version=state.get('version'), exists=state['exists'], complete=False)
    if state.get('projectName', report['name']) != report['name']:
        raise ValueError('Project 回读名称不符。')
    if not state['exists']:
        raise ValueError('Project 不存在。')
    items = state.get('items')
    if not isinstance(items, list):
        raise ValueError('工程缺少 items 数组。')
    counts = Counter()
    checks, plans, identities = [], [], set()
    unknown, packages, needed = Counter(), set(), set()
    images = []
    for i, row in enumerate(items, 1):
        label = f'第 {i} 项'
        try:
            kind, ids, values = _parse(api, row)
            label = _label(kind, values)
            if (kind, values) in identities:
                raise ValueError('工程成员重复')
            identities.add((kind, values))
            action = row['upgradeAction']
            counts[action] += 1
            probes = _probes(kind, ids, values)
            if not probes:
                unknown[kind] += 1
                continue
            if not row['takeAction'] or action == 2:
                counts['inactive'] += 1
                continue
            if action != 1:
                if kind == 49:
                    images.append(values[0])
                if kind == 57:
                    packages.add(values)
                if kind == 58:
                    root, *path = values
                    needed.add((root, root, '.'))
                    for depth, package in enumerate(path[:-1]):
                        needed.add((package, root, ':'.join(path[:depth]) or ':'))
            plans.append((label, action, len(probes)))
            checks.extend(probes)
        except ValueError as exc:
            report['errors'].append(f'{label}，{exc}。')
    report['summary'] = dict(total=len(items), copy=counts[0], delete=counts[1], copyProp=counts[3],
                             inactive=counts['inactive'], checked=0, unchecked=len(items))
    report['uncheckedTypes'] = dict(unknown)
    if not items:
        report['warnings'].append('工程没有成员。')
    if unknown:
        report['errors'].append(f'存在暂未支持的工程类型及数量 {dict(unknown)}，无法确认定义完整性。')
    if counts['inactive']:
        report['warnings'].append(f"{counts['inactive']} 个成员关闭 Upgrade 或 Action 为 None，未检查源定义。")
    for parent in sorted(needed - packages):
        report['warnings'].append(f'未随工程迁移父包 {_label(57, parent)}，请确认目标环境已有该包。')
    results = iter(presence(api, checks))
    for label, action, size in plans:
        present = [next(results) for _ in range(size)]
        if action == 1 and any(present):
            report['errors'].append(f'Delete 在源端仍有定义或程序 {label}。')
        if action != 1 and not all(present):
            report['errors'].append(f'缺少待复制定义、程序或 SQL 文本 {label}。')
        report['summary']['checked'] += 1
        report['summary']['unchecked'] -= 1
    # A valid source key does not guarantee that AD will serialize all image languages.
    for name, risk in zip(images, presence(api, [_svg_export_risk(n) for n in images])):
        if risk:
            report['warnings'].append(
                f'Image {name} 为 CONTSTYLE=900 且有 SVG 语言内容。'
                '8.60 AD 导出可能重复主图字节，请分别核对迁移前后的 PSCONTENT 和 PSCONTENTLANG。')
    if original is not None:
        _compare_baseline(api, report, state, original)
    end = read(api, 'project', report['name'])
    if end.get('version') != state.get('version') or end.get('items') != items:
        report['errors'].append('核对期间工程发生变化，请重新验证。')
    report['complete'] = not report['summary']['unchecked'] and not report['errors']
