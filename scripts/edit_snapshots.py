"""Append-only editing snapshots. The legacy filename is a lookup key, never a write target."""
import hashlib
import json
from pathlib import Path
import re
import uuid

SEAL = '_snapshotSha256'
AUTO = re.compile(r'^[0-9a-f]{20}__')


def unique(path):
    path = Path(path).resolve()
    # Prefix so that truncating human-readable names never drops the nonce.
    return path.with_name(uuid.uuid4().hex[:20] + '__' + path.name)


def digest(data):
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def publish(path, raw):
    """Exclusive publication even if two editors choose the very same output."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never replace an existing file or follow an existing symlink. An incomplete
    # file is rejected by read() even if another process observes it during a write.
    with path.open('xb') as stream:
        stream.write(raw)
    return path


def save(path, data):
    body = dict(data)
    body.pop(SEAL, None)
    body[SEAL] = digest(body)
    return publish(path, (json.dumps(body, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def capture(api, key, data, *, fixed=False):
    try:
        return save(Path(key).resolve() if fixed else unique(key), data)
    except FileExistsError as exc:
        raise api.PSAPIError('目标快照已存在，未覆盖。请改用新的文件名。') from exc
    except (ValueError, OSError) as exc:
        raise api.PSAPIError('无法创建独立的编辑快照，请检查临时目录。') from exc


def read(api, path, draft=None):
    path = Path(path).resolve()
    data = json.loads(path.read_text('utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('快照必须是对象。')
    sealed = SEAL in data
    seal = data.pop(SEAL, None)
    if (sealed or AUTO.match(path.name)) and seal != digest(data):
        raise api.PSAPIError('原始快照校验失败，文件已损坏或被改动，未写入。')
    if draft:
        bound = sidecar(draft)
        if path != bound and bound.is_file() and digest(read(api, bound)) != digest(data):
            raise api.PSAPIError('编辑稿已绑定不同的原始快照。请先比较、合并到新文件，不能直接切换基线。')
    return data


def protected(path):
    """Check aliases before using --output, including user-named snapshot copies."""
    path = Path(path).resolve()
    if not path.exists():
        return False
    if (sidecar(path).exists() or path.name.lower().endswith(
            ('.structure.json', '.snapshot.json', '.map.json', '.receipt.json'))):
        return True
    if path.is_file():
        try:
            with path.open('rb') as stream:
                stream.seek(max(0, path.stat().st_size - 160))
                return SEAL.encode('ascii') in stream.read()
        except OSError:
            return True
    return False


def resolve(api, key):
    """Retain implicit lookup only where every candidate is equivalent (including dependencies)."""
    key = Path(key).resolve()
    chosen = first = None
    try:
        candidates = ([key] if key.is_file() else [])
        candidates.extend(p for p in key.parent.glob('?' * 20 + '__' + key.name)
                          if AUTO.match(p.name) and AUTO.sub('', p.name, count=1) == key.name)
        for path in candidates:
            if chosen is None:
                chosen = path
                continue
            first = first or digest(read(api, chosen))
            if first != digest(read(api, path)):
                raise api.PSAPIError('存在不同的编辑基线，不能推断版本。请使用原稿旁的快照或显式指定首次读取的 --snapshot。')
    except (ValueError, OSError) as exc:
        raise api.PSAPIError('无法核对历史快照，请显式指定原始 --snapshot。') from exc
    return chosen or key


def sidecar(draft):
    return Path(str(Path(draft).resolve()) + '.snapshot.json')


def bind(api, draft, baseline):
    """Pin a user-created patch once. A competing attempt may only bind identical content."""
    path = sidecar(draft)
    try:
        save(path, baseline)
    except FileExistsError:
        try:
            if digest(read(api, path)) != digest(baseline):
                raise api.PSAPIError('编辑稿已绑定不同的原始快照，请先合并到新文件。')
        except (ValueError, OSError) as exc:
            raise api.PSAPIError('编辑稿旁的快照不可读，未切换版本。') from exc
    except (ValueError, OSError) as exc:
        raise api.PSAPIError('无法为编辑稿固定原始快照，未写入。') from exc
    return path


def draft_file(api, path, patch, baseline):
    path = Path(path).resolve()
    if path.exists() or sidecar(path).exists():
        raise api.PSAPIError('目标编辑稿或旁附快照已存在，请使用新文件名。')
    try:
        # Exclusive creation also arbitrates two simultaneous --draft requests.
        save(sidecar(path), baseline)
        publish(path, (json.dumps(patch, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    except (ValueError, OSError) as exc:
        raise api.PSAPIError('无法新建编辑稿，已有文件未覆盖。') from exc
    return path
