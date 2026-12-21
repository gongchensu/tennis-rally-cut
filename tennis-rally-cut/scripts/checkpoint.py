"""Save a local, versioned snapshot of small review tables. Never copy the video."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from datetime import datetime, timezone


def read_table(path):
    if path.suffix.lower() not in {'.csv', '.json', '.md', '.txt', '.tsv'}:
        raise ValueError('select only notes and review tables')
    if not path.is_file() or not 0 < path.stat().st_size <= 16 * 1024 * 1024:
        raise ValueError('expected a nonempty review file up to 16 MiB')
    return path.read_bytes()


def save(work, files, stage, pending, next_step):
    if not all(field.strip() for field in (stage, pending, next_step)):
        raise ValueError('include stage, unresolved points and next step')
    root = work / 'tennis-checkpoints'
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    dest = Path(tempfile.mkdtemp(prefix=stamp + '-', dir=root))
    items = []
    for i, path in enumerate(files):
        data = read_table(path)
        name = f'{i:03d}-{path.name}'
        (dest / name).write_bytes(data)
        items.append(dict(file=name, original=str(path.resolve()),
                          sha256=hashlib.sha256(data).hexdigest()))
    manifest = dict(stage=stage, pending=pending, next_step=next_step, items=items)
    # Publish the marker last. Interrupted writes never replace an earlier snapshot.
    temp = dest / 'incomplete'
    temp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf8')
    temp.replace(dest / 'resume.json')
    return dest


def verify(dest):
    manifest = json.loads((dest / 'resume.json').read_text(encoding='utf8'))
    if not manifest['items']:
        raise ValueError('no review files')
    for item in manifest['items']:
        path = dest / item['file']
        if path.resolve().parent != dest.resolve() or path.is_symlink():
            raise ValueError('invalid checkpoint path')
        if hashlib.sha256(read_table(path)).hexdigest() != item['sha256']:
            raise ValueError('review file changed')
    return {k: manifest[k] for k in ('stage', 'pending', 'next_step')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=Path('work'))
    commands = parser.add_subparsers(dest='command', required=True)
    save_cmd = commands.add_parser('save')
    save_cmd.add_argument('--stage', required=True)
    save_cmd.add_argument('--pending', required=True)
    save_cmd.add_argument('--next', required=True)
    save_cmd.add_argument('files', nargs='+', type=Path)
    commands.add_parser('verify').add_argument('folder', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'save':
            print(save(args.work, args.files, args.stage, args.pending, args.next))
        else:
            print(json.dumps(verify(args.folder), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f'Checkpoint unavailable. Check local files. {exc}')


if __name__ == '__main__':
    main()
