"""Read-only deployment inventory. Match patch contents, never compare version numbers across databases."""
import hashlib
import json
from pathlib import Path
import re

import server_capabilities as capabilities

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'assets/deployment.json'
ENDPOINT = 'AI_OPER_APP_PKG_POST.v1/'


def source_hash(text):
    # Normalize the API's newline convention only for comparing PeopleCode text.
    # Native project files, including XML whitespace and compiled blocks, are hashed as bytes.
    return hashlib.sha256(text.replace('\r\n', '\n').replace('\r', '\n').strip().encode('utf-8')).hexdigest()


class InventoryError(ValueError):
    """A safe, actionable inventory diagnostic without server connection details."""


def _require(condition, message):
    if not condition:
        raise InventoryError(message)


def _digest_ok(value):
    return isinstance(value, str) and bool(re.fullmatch('[0-9a-f]{64}', value))


def _unique(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs), '部署清单存在重复的 JSON 键。')
    return result


def _check_entry(entry):
    project = entry['project']
    _require(re.fullmatch(r'[A-Z][A-Z0-9_]{0,29}', project), '工程名称无效。')
    _require(set(entry['files']) == {project + '.XML', project + '.ini'}
             and all(map(_digest_ok, entry['files'].values())), f'{project} 文件哈希清单无效。')
    _require(all(type(entry[k]) is int and entry[k] > 0 for k in ('members', 'compiledClasses')),
             f'{project} 缺少有效成员数、编译程序数。')


def check_files(directory, entry):
    directory = Path(directory)
    project = entry['project']
    _check_entry(entry)
    _require(directory.is_dir() and {f.name for f in directory.iterdir()} == set(entry['files']),
             f'{project} 工程目录缺失或存在未登记文件。')
    for name, digest in entry['files'].items():
        path = directory / name
        _require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
                 f'{name} 原始字节 SHA-256 不符。')


def load(root=ROOT):
    """Validate the single manifest and all files it says are actually shipped."""
    root = Path(root)
    data = json.loads((root / MANIFEST).read_text('utf-8-sig'), object_pairs_hook=_unique)
    _require(type(data['schemaVersion']) is int and data['schemaVersion'] == 1, '部署清单格式版本不受支持。')
    _require(data['toolsRelease'] and data['stableReference'] and data['skillState'], '缺少发行或工具版本。')
    version = re.search(r'(?m)^\s*version:\s*(\S+)\s*$', (root / 'SKILL.md').read_text('utf-8-sig'))
    _require(version and version[1] == data['skillVersion'], '部署清单与 SKILL.md 版本不一致。')
    base, patches, online = data['baseline'], data['patches'], data['online']
    origin = data.get('patchBaseline', base)
    integrated = data.get('integrated')
    if origin is not base:
        _check_entry(origin)
        _require(origin['project'] == base['project'] and origin['distribution'] == 'archive'
                 and origin['id'] == base['project'] + '@' + origin['date']
                 and origin['date'] < base['date'] and set(origin['programs']) == set(base['programs'])
                 and integrated and _digest_ok(base['zipSha256']), '旧补丁基线与当前完整工程的关系无效。')
    else:
        _require(not integrated and online, '缺少补丁后的程序依据。')
    _require(base['project'] == 'C_META_DATA_PKG' and isinstance(patches, list) and patches,
             '缺少完整安装基线或补丁记录。')
    # Shared classes are part of the full project, outside the MetaData patch lineage.
    dependencies = base.get('runtimeDependencies', {})
    _require(isinstance(dependencies, dict) and not dependencies.keys() & base['programs'].keys()
             and all(re.fullmatch(r'(?:C_COMMONS_PKG|C_JSON_API)(?::[A-Za-z0-9_]+){1,3}', k) and _digest_ok(v)
                     for k, v in dependencies.items()), '完整工程的公共依赖程序名或哈希无效。')
    check_files(root / base['project'], base)
    support = data['supportFiles']
    required = {'assets/security/' + s for s in ('manifest.json', 'pscli-roles.dat', 'roles-import.dms')}
    _require(set(support) == required, '安装许可权及角色交付文件清单不完整。')
    for name, digest in support.items():
        _require(hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, f'{name} SHA-256 不符。')
    bundled = set()
    patch_dir = root / 'assets/patches'
    previous = None
    names = {base['project']}
    entries = [origin, *patches]
    if integrated:
        entries.extend([integrated, base])
    if online:
        entries.append(online)
    for entry in entries:
        programs = entry['programs']
        _require(entry['date'] and entry['evidence'] and isinstance(entry['features'], list)
                 and entry['features'] and programs and programs.keys() <= base['programs'].keys(),
                 '补丁类必须可追溯到完整基线，且需登记验收功能。')
        for group, fields in entry.get('capabilities', {}).items():
            for key, value in fields.items():
                _require(type(value) is capabilities.FEATURES.get(group, {}).get(key),
                         '能力清单存在未知或类型错误的声明。')
        for path, digest in programs.items():
            _require(re.fullmatch(r'C_META_DATA_PKG(?::[A-Za-z0-9_]+){1,3}', path) and _digest_ok(digest),
                     '程序键或源码哈希无效。')
    # Schema 1 is one cumulative lineage. Each successor must really contain every overwritten program.
    for patch in patches:
        project = patch['project']
        _check_entry(patch)
        _check_entry(patch['snapshot'])
        _require(project not in names and patch['snapshot']['project'] == base['project'],
                 '补丁名称重复或同期快照名称无效。')
        _require(patch['members'] == patch['compiledClasses'] == len(patch['programs']),
                 f'{project} 程序与成员数量不符。')
        _require(patch['requires'] == origin.get('id', origin['project']) and patch['distribution'] in ('bundled', 'archive'),
                 f'{project} 的前置基线或交付方式无效。')
        _require(patch['supersedes'] == ([previous['project']] if previous else [])
                 and (not previous or previous['programs'].keys() <= patch['programs'].keys()),
                 f'{project} 补丁覆盖顺序或类范围不完整。')
        _require('zipSha256' not in patch or _digest_ok(patch['zipSha256']), f'{project} ZIP 哈希无效。')
        if patch['distribution'] == 'bundled':
            check_files(patch_dir / project, patch)
            bundled.add(project)
        previous = patch
        names.add(project)
    _require(({p.name for p in patch_dir.iterdir()} if patch_dir.is_dir() else set()) == bundled,
             '随包补丁目录与清单不符。')
    _require(previous.get('capabilities'), '最后一批补丁缺少能力声明。')
    if integrated:
        _require(integrated['requires'] == previous['project'] and integrated['distribution'] == 'included'
                 and 'files' not in integrated and base['supersedes'] == [previous['project']]
                 and not bundled, '已合入完整工程的历史补丁不能重复分发。')
        expected = dict(origin['programs'])
        declarations = {}
        for item in (*patches, integrated):
            expected.update(item['programs'])
            for group, flags in item.get('capabilities', {}).items():
                declarations.setdefault(group, {}).update(flags)
        revisions = base.get('revisions', {})
        _require(isinstance(revisions, dict) and revisions and base.get('revisionEvidence')
                 and all(k in expected and expected[k] != v for k, v in revisions.items()),
                 '完整工程修订与原有程序范围或版本不符。')
        expected.update(revisions)
        _require(expected == base['programs'] and declarations == base['capabilities'],
                 '完整工程与已合入的程序或能力不符。')
    if online:
        required = base['project'] if integrated else previous['project']
        # A program-only fix inherits the full baseline's capability declarations.
        program_only = (integrated and online.get('capabilities') == {} and
                        all(base['programs'][key] != digest for key, digest in online['programs'].items()))
        _require((online.get('capabilities') or program_only) and online['requires'] == required
                 and online['distribution'] == 'onlineOnly' and online['id'] not in names
                 and 'files' not in online, '在线改动与最后一批导出不匹配。')
    return data


def _read_programs(api, paths):
    result = {}
    for path in paths:
        data = api._api_call(ENDPOINT, dict(operationType='viewPeopleCode', packageRoot=path.split(':')[0],
                                            classPath=path))
        if (data.get('classPath') != path or data.get('programExists') is not True
                or type(data.get('version')) is not int or data['version'] < 0
                or not isinstance(data.get('peoplecode'), str) or not data['peoplecode'].strip()):
            raise InventoryError(f'{path} 缺少有效的程序、源码或独立数据库版本。')
        result[path] = dict(version=data['version'], sourceSha256=source_hash(data['peoplecode']))
    return result


def inspect(api, catalog):
    base, patches, online = catalog['baseline'], catalog['patches'], catalog['online']
    dependencies = base.get('runtimeDependencies', {})
    tracked = [*base['programs'], *dependencies]
    programs = _read_programs(api, tracked)
    remote = capabilities.fetch(api)
    _require(programs == _read_programs(api, tracked), '核对时程序发生变化，请重新检查。')
    actual = {name: row['sourceSha256'] for name, row in programs.items() if name not in dependencies}
    expected, declarations, matches, covered = {}, {}, [], []
    report = dict(environment=api.ENVIRONMENT, programs=programs, status='review', candidatePatch=None,
                  matchedLevel=None, coveredPatches=[], issues=[], capabilities={})
    # An archived patch sequence belongs to its original full export. Newer
    # installations must never be evaluated by applying that sequence again.
    origin = catalog.get('patchBaseline', base)
    levels = [origin, *patches]
    if origin is not base:
        levels.extend([catalog['integrated'], base])
    if online:
        levels.append(online)
    for entry in levels:
        name = entry.get('id') or entry['project']
        for path, digest in entry['programs'].items():
            if actual[path] == digest:
                programs[path]['matches'] = name
        expected.update(entry['programs'])
        for group, flags in entry.get('capabilities', {}).items():
            declarations.setdefault(group, {}).update(flags)
        if entry in patches:
            covered.append(name)
        if actual == expected:
            matches.append((name, list(covered), {k: dict(v) for k, v in declarations.items()}))
    if len(matches) != 1:
        report['issues'].append('程序组合不属于唯一已知基线，可能为分批安装或另有改动。请先比对差异，避免覆盖。')
        return report

    level, covered, requirements = matches[0]
    report.update(matchedLevel=level, coveredPatches=covered)
    for name, digest in dependencies.items():
        if programs[name]['sourceSha256'] == digest:
            programs[name]['matches'] = base['project']
        else:
            report['issues'].append(f'{name} 与完整工程中的公共类不同。请用 AD 比较源码并保留目标改动。')
    if not requirements and remote is not None:
        report['issues'].append('源码与服务端能力声明不一致，请核对读写服务绑定。')
    for group, flags in requirements.items():
        for key, wanted in flags.items():
            value = capabilities.value(remote, group, key) if remote else None
            report['capabilities'][group + '.' + key] = value
            if type(value) is not type(wanted) or value != wanted:
                report['issues'].append(f'未确认 {group}.{key}，请核对部署与活动绑定。')
    if report['issues']:
        return report
    latest = patches[-1]
    if origin is not base and level not in (base['project'], online and online['id']):
        report['issues'].append('已识别旧安装版本。请先用 AD 比较当前完整工程，核对本地修改和迁移键。不要重放归档补丁。')
    elif not online:
        report.update(status='current', advice='核对的程序和能力与随包完整工程一致，无需重放旧补丁。')
    elif level == online['id']:
        report.update(status='current', advice='已包含清单中的在线改动，无需补丁。重放旧补丁会覆盖较新的程序。')
    elif origin is not base or level == latest['project']:
        report.update(status='onlineOnly', advice='已包含全部归档补丁。后续在线改动尚无原生交付文件。')
    else:
        location = '随包提供' if latest['distribution'] == 'bundled' else '仅在维护归档中提供'
        report.update(status='patchAvailable', candidatePatch=latest['project'],
                      advice=f"可评估累计补丁 {latest['project']}（{location}）。无需逐批叠加，后续在线改动尚未导出。")
    return report


def _display(catalog, live):
    base = catalog['baseline']
    print(f"ps-cli {catalog['skillVersion']}（{catalog['skillState']}）  正式发行记录 {catalog['stableReference']}")
    print(f"完整安装基线  {base['project']}  {base['date']}  Tools {catalog['toolsRelease']}")
    for patch in catalog['patches']:
        location = '随包' if patch['distribution'] == 'bundled' else '归档'
        previous = '  覆盖 ' + ', '.join(patch['supersedes']) if patch['supersedes'] else ''
        print(f"{location}  {patch['project']}{previous}  {'、'.join(patch['features'])}")
    if catalog.get('online'):
        print('仅在线  ' + '、'.join(catalog['online']['features']))
    elif catalog.get('integrated'):
        print('完整工程包含  ' + '、'.join(base['features']) + '。无需重放上述归档补丁。')
    print('随包文件 SHA-256 通过。归档文件需在维护项目核对。')
    if live:
        print(f"环境 {live['environment']}  程序匹配 {live['matchedLevel'] or '待核对'}（仅核对清单列出的程序与能力）")
        for path, item in live['programs'].items():
            print(f"  {path}  v{item['version']}  {item.get('matches', '未知源码')}")
        print(live.get('advice') or '\n'.join(live['issues']))


def command(api, args):
    report = dict(readOnly=True, valid=False)
    try:
        catalog = load()
        report.update(catalog=catalog, bundledFilesVerified=True)
        if not args.offline:
            if args.environment is not None:
                _require(args.environment.strip(), '请指定有效的环境名。')
                api._reload_runtime(args.environment)
                _require(api.ENVIRONMENT == args.environment, '未能选定指定的环境。')
            _require(not api._RUNTIME_ERROR, '请先配置要检查的环境。')
            report['live'] = inspect(api, catalog)
        report['valid'] = not report.get('live', {}).get('issues')
    except (api.PSAuthError, api.PSAPIError):
        report['error'] = '无法读取程序或能力声明，请核对当前环境、只读权限和服务绑定。未给出补丁建议。'
    except InventoryError as exc:
        report['error'] = str(exc)
    except (OSError, KeyError, TypeError, AttributeError, ValueError):
        report['error'] = '清单或环境不可用，请核对文件、环境及程序状态。'
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif 'error' in report:
        print(report['error'])
    else:
        _display(catalog, report.get('live'))
    if not report['valid']:
        raise SystemExit(1)
    return report
