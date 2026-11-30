import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

REPO = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')

def api(path, query=None):
    url = 'https://api.github.com' + path
    if query:
        url += '?' + urlencode(query)
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'AMRFVS/0.1'}
    token = os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = 'Bearer ' + token
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return json.load(response)

def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(cfg['poll_seconds'], int) or cfg['poll_seconds'] < 60:
        raise ValueError('poll_seconds must be an integer >= 60')
    seen = set()
    for p in cfg['projects']:
        if p['id'] in seen:
            raise ValueError('Duplicate project id: ' + p['id'])
        seen.add(p['id'])
        if not REPO.fullmatch(p['repository']):
            raise ValueError('Invalid repository: ' + p['repository'])
        if not p.get('branch'):
            raise ValueError('Branch is required')
        if not isinstance(p.get('enabled'), bool):
            raise ValueError('enabled must be a boolean')
    return cfg

def inspect_project(p, fetch=api):
    root = '/repos/' + p['repository'] + '/actions'
    query = {'branch': p['branch'], 'per_page': 1}
    if p.get('workflow_id'):
        wf = str(p['workflow_id'])
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', wf):
            raise ValueError('Invalid workflow identifier')
        root_runs = root + '/workflows/' + wf + '/runs'
    else:
        root_runs = root + '/runs'
    runs = fetch(root_runs, query).get('workflow_runs', [])
    if not runs:
        return {'state': 'no_runs_found'}
    run = runs[0]
    fields = ('id', 'run_number', 'status', 'conclusion', 'head_sha', 'html_url', 'name', 'updated_at', 'run_attempt')
    result = {k: run.get(k) for k in fields}
    jobs = []
    page = 1
    while True:
        batch = fetch(root + f"/runs/{run['id']}/attempts/{run.get('run_attempt') or 1}/jobs", {'per_page': 100, 'page': page}).get('jobs', [])
        jobs.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    result['jobs'] = [{'name': j.get('name'), 'status': j.get('status'), 'conclusion': j.get('conclusion'), 'steps': [{k:s.get(k) for k in ('name','status','conclusion')} for s in j.get('steps', [])]} for j in jobs]
    result['failed_steps'] = [{'job': j['name'], 'step': s['name']} for j in result['jobs'] for s in j['steps'] if s['conclusion'] in ('failure','timed_out')]
    result['mathematical_certification'] = 'not assessed'
    return result

def cycle(cfg, state_dir):
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for p in cfg['projects']:
        if not p['enabled']:
            results[p['id']] = {'state': 'disabled'}
            continue
        try:
            results[p['id']] = inspect_project(p)
        except HTTPError as e:
            results[p['id']] = {'state': 'error', 'message': f'GitHub HTTP {e.code}'}
        except Exception as e:
            results[p['id']] = {'state': 'error', 'message': str(e)}
    report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'projects': results}
    dest = state_dir / 'latest.json'
    tmp = state_dir / 'latest.tmp'
    tmp.write_text(json.dumps(report, indent=2), encoding='utf-8')
    tmp.replace(dest)
    # Record only changes, not duplicate five-minute observations.
    history = state_dir / 'history.jsonl'
    fingerprint = json.dumps(results, sort_keys=True, ensure_ascii=False)
    last = state_dir / 'last-fingerprint.json'
    if not last.exists() or last.read_text(encoding='utf-8') != fingerprint:
        with history.open('a', encoding='utf-8') as f:
            f.write(json.dumps(report, ensure_ascii=False) + '\n')
        last.write_text(fingerprint, encoding='utf-8')
    print(json.dumps(report, indent=2), flush=True)
    return report
