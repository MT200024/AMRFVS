import argparse
import json
import time
from .monitor import load_config, cycle
from .research import register, add_obligation, note, dashboard, integrity


def main():
    parser = argparse.ArgumentParser(description='AMRFVS research registry and GitHub monitoring')
    parser.add_argument('--config', default='config/projects.json')
    parser.add_argument('--state-dir', default='state')
    parser.add_argument('--research-dir', default='research')
    sub = parser.add_subparsers(dest='mode', required=True)
    for mode in ('once', 'watch', 'dashboard'):
        sub.add_parser(mode)
    p = sub.add_parser('register')
    p.add_argument('project'); p.add_argument('--title', required=True); p.add_argument('--manuscript', required=True)
    p = sub.add_parser('obligation')
    p.add_argument('project'); p.add_argument('key'); p.add_argument('--statement', required=True); p.add_argument('--source-ref', required=True); p.add_argument('--depends', nargs='*', default=[]); p.add_argument('--kind', choices=['theorem','lemma','definition','proposition','corollary','conjecture','calculation'], default='theorem')
    p = sub.add_parser('note')
    p.add_argument('project'); p.add_argument('key'); p.add_argument('message')
    p = sub.add_parser('integrity'); p.add_argument('project')
    args = parser.parse_args()
    try:
        if args.mode in ('once', 'watch'):
            while True:
                cfg = load_config(args.config)
                cycle(cfg, args.state_dir)
                if args.mode == 'once': return
                time.sleep(cfg['poll_seconds'])
        root = args.research_dir
        if args.mode == 'register': result = register(root, args.project, args.title, args.manuscript)
        elif args.mode == 'obligation': result = add_obligation(root, args.project, args.key, args.statement, args.source_ref, args.depends, args.kind)
        elif args.mode == 'note': result = note(root, args.project, args.key, args.message)
        elif args.mode == 'dashboard': result = dashboard(root)
        elif args.mode == 'integrity':
            ok = integrity(root, args.project)
            print(json.dumps({'project': args.project, 'manuscript_integrity': ok})); return 0 if ok else 1
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except KeyboardInterrupt:
        print('Monitoring stopped.')
    except (ValueError, OSError, KeyError) as e:
        parser.exit(1, f'AMRFVS: {e}\n')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
