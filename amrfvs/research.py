"""Local research registry. Evidence is tracked separately from mathematical claims."""
from .release import default_release
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}')


def valid_id(value):
    if not ID.fullmatch(value):
        raise ValueError(f'Invalid identifier: {value}')
    return value


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def project_path(root, project):
    return Path(root) / valid_id(project) / 'research.json'


def load(root, project):
    return json.loads(project_path(root, project).read_text(encoding='utf-8'))


def register(root, project, title, manuscript):
    dest = project_path(root, project)
    if dest.exists():
        raise ValueError('Project already registered; refusing to replace authoritative snapshot.')
    source = Path(manuscript)
    if not source.is_file():
        raise ValueError('Manuscript must be an existing file.')
    sha = digest(source)
    snapshot = dest.parent / 'manuscripts' / (sha + source.suffix.lower())
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, snapshot)
    if digest(snapshot) != sha:
        snapshot.unlink()
        raise ValueError('Source changed during copying; retry.')
    data = {'id': project, 'title': title, 'manuscript': {'original_name': source.name, 'snapshot': snapshot.relative_to(dest.parent).as_posix(), 'sha256': sha}, 'obligations': {}, 'engine_release': default_release()}
    save(dest, data)
    return data


def integrity(root, project, data=None):
    data = data if data is not None else load(root, project)
    m = data['manuscript']
    snapshot = project_path(root, project).parent / m['snapshot']
    return snapshot.is_file() and digest(snapshot) == m['sha256']


def add_obligation(root, project, key, statement, source_ref, depends=(), kind='theorem'):
    valid_id(key)
    data = load(root, project)
    if not integrity(root, project, data):
        raise ValueError('Manuscript integrity check failed.')
    obs = data['obligations']
    if key in obs:
        raise ValueError('Obligation already exists; refusing to overwrite.')
    if not statement.strip() or not source_ref.strip():
        raise ValueError('Statement and source reference are required.')
    if len(set(depends)) != len(depends) or any(d not in obs for d in depends):
        raise ValueError('Dependencies must be unique, previously registered obligations.')
    obs[key] = {'kind': kind, 'statement': statement, 'source_ref': source_ref, 'depends': list(depends), 'status': 'open', 'notes': []}
    save(project_path(root, project), data)
    return obs[key]


def note(root, project, key, message):
    data = load(root, project)
    if not integrity(root, project, data):
        raise ValueError('Manuscript integrity check failed.')
    if not message.strip():
        raise ValueError('Note cannot be empty.')
    item = data['obligations'][key]
    item['notes'].append({'at': datetime.now(timezone.utc).isoformat(), 'text': message})
    save(project_path(root, project), data)
    return item


def dashboard(root):
    rows = []
    for path in sorted(Path(root).glob('*/research.json')):
        data = load(root, path.parent.name)
        obs = data['obligations']
        rows.append({'id': data['id'], 'title': data['title'], 'manuscript_integrity': integrity(root, path.parent.name, data), 'obligations': len(obs), 'open': sum(o['status'] == 'open' for o in obs.values()), 'mathematical_certification': 'not assessed', 'engine_release': data.get('engine_release', {'status': 'legacy_unpinned'})})
    return rows
