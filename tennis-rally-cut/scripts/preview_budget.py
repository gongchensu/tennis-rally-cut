"""Local preview preflight for both tennis skills. No network calls or media output."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import wave

MIB = 1024 * 1024
WARN, STOP, OFFLINE = 30 * MIB, 45 * MIB, 12 * MIB
BATCH, SMALL = 512 * 1024, 128 * 1024


def transcript(thread):
    """Only inspect the active thread. Ambiguous or unavailable logs use the ledger."""
    if not re.fullmatch(r'[0-9a-fA-F-]{32,36}', thread):
        return None
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    try:
        hits = list((home / 'sessions').rglob(f'*-{thread}.jsonl'))
        return hits[0] if len(hits) == 1 else None
    except OSError:
        return None


def scan(path, state):
    """Count serialized bytes since compaction. Read only complete appended records."""
    if path is None:
        return False
    with path.open('rb') as stream:
        stat = os.fstat(stream.fileno())
        identity = f'{stat.st_dev}/{stat.st_ino}'
        if state['identity'] and (identity != state['identity'] or stat.st_size < state['offset']):
            return False
        state['identity'] = identity
        stream.seek(state['offset'])
        while stream.tell() < stat.st_size:
            raw = stream.readline()
            if not raw.endswith(b'\n'):
                return False
            obj = json.loads(raw)
            if not isinstance(obj, dict) or not isinstance(obj.get('type'), str):
                return False
            if obj['type'] == 'compacted':
                # A compacted record can itself contain retained history.
                state.update(observed=len(raw), pending=0, reserved=0)
            elif obj['type'] == 'response_item':
                state['observed'] += len(raw)
                # Replace outstanding estimates with logged media, never with text alone.
                if b'data:image/' in raw or b'data:audio/' in raw:
                    state['pending'] = max(0, state['pending'] - len(raw))
            state['offset'] = stream.tell()
    return state['observed'] > 0


def cost(files):
    total = 0
    for file in files:
        size = file.stat().st_size
        if not file.is_file() or not 0 < size <= BATCH:
            raise ValueError('empty or oversized preview')
        suffix = file.suffix.lower()
        if suffix == '.wav':
            with wave.open(str(file), 'rb') as clip:
                if (clip.getnchannels() != 1 or clip.getsampwidth() != 2
                        or clip.getframerate() not in (8000, 16000)
                        or not 0 < clip.getnframes() <= 4 * clip.getframerate()):
                    raise ValueError('use up to 4 s of mono 8/16 kHz PCM16')
        elif suffix not in ('.jpg', '.jpeg', '.png'):
            raise ValueError('use cropped JPEG/PNG or short WAV')
        # Base64, 25% conversion allowance and per-file framing.
        total += 5 * ((size + 2) // 3) + 4096
    return total


def account(work, thread, path, amount=0):
    """Serialize both skills' reservations, including concurrent preflights."""
    work.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(thread.encode()).hexdigest()
    with closing(sqlite3.connect(work / 'tennis-preview.sqlite3', timeout=30)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS budgets (id TEXT PRIMARY KEY, data TEXT)')
        row = db.execute('SELECT data FROM budgets WHERE id=?', (key,)).fetchone()
        state = json.loads(row[0]) if row else dict(identity='', offset=0, observed=0,
                                                     pending=0, reserved=0)
        # When a missing log first appears, its old compaction markers predate
        # some or all of the offline work. Keep that allowance conservatively.
        offline = state['reserved'] if not state['identity'] else 0
        try:
            online = scan(path, state)
        except (OSError, ValueError, RecursionError):
            online = False
        if offline:
            state['reserved'] = max(offline, state['reserved'])
            state['pending'] = max(offline, state['pending'])
        used = state['observed'] + state['pending']
        left = STOP - used
        if not online:
            left = min(left, OFFLINE - state['reserved'])
        small = not online or used + amount >= WARN
        limit = SMALL if small else BATCH
        if left <= 0 or amount >= left:
            action = 'STOP'
        elif amount > limit:
            action = 'SHRINK'
        else:
            action = 'WARN' if small else 'OK'
            state['pending'] += amount
            state['reserved'] += amount
        db.execute('INSERT OR REPLACE INTO budgets VALUES (?, ?)', (key, json.dumps(state)))
    return dict(action=action, mode='history' if online else 'ledger',
                used_mib=round(used / MIB, 3), batch_kib=round(amount / 1024, 1),
                batch_limit_kib=limit // 1024, remaining_before_mib=round(max(0, left) / MIB, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=Path('work'))
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('status')
    commands.add_parser('reserve').add_argument('files', nargs='+', type=Path)
    args = parser.parse_args()
    thread = os.getenv('CODEX_THREAD_ID', '')
    try:
        amount = cost(args.files) if args.command == 'reserve' else 0
        result = account(args.work, thread, transcript(thread), amount)
    except (OSError, sqlite3.Error, ValueError, EOFError, wave.Error, KeyError, TypeError) as exc:
        print('STOP: preview unavailable. Check budget or input locally.', type(exc).__name__)
        return 2
    print(json.dumps(result))
    return 0 if result['action'] in ('OK', 'WARN') else 2


if __name__ == '__main__':
    sys.exit(main())
