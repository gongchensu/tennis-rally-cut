import json
from pathlib import Path
import tempfile
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor

from checkpoint import save, verify
from preview_budget import account, cost, MIB, STOP, WARN, SMALL, BATCH, OFFLINE


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / 'sample.jsonl'
        self.append()

    def append(self, kind='response_item', text='text'):
        with self.log.open('a', encoding='utf8') as f:
            f.write(json.dumps(dict(type=kind, payload=text)) + '\n')

    def check(self, amount=0):
        return account(self.root, 'test', self.log, amount)

    def test_thresholds(self):
        self.assertEqual(self.check(BATCH + 1)['action'], 'SHRINK')
        for _ in range(WARN // BATCH - 1):
            self.assertEqual(self.check(BATCH)['action'], 'OK')
        self.assertEqual(self.check(BATCH)['action'], 'SHRINK')
        for _ in range(BATCH // SMALL - 1):
            self.check(SMALL)
        self.assertEqual(self.check(SMALL)['action'], 'WARN')
        for _ in range((STOP - WARN) // SMALL - 1):
            self.assertEqual(self.check(SMALL)['action'], 'WARN')
        self.assertEqual(self.check(SMALL)['action'], 'STOP')
        self.assertEqual(self.check()['used_mib'], (STOP - SMALL) / MIB)

    def test_logged_media_and_compaction(self):
        self.check(BATCH)
        self.append(text='a' * 32768)
        self.assertGreater(self.check()['used_mib'], 0.5)
        self.append(text='data:image/jpeg;base64,' + 'x' * BATCH)
        self.assertAlmostEqual(self.check()['used_mib'], 0.531, places=2)
        self.append('compacted', 'x' * 65536)
        self.assertAlmostEqual(self.check()['used_mib'], 0.063, places=2)
        self.assertEqual(self.check(), self.check())

    def test_missing_and_corrupt_history(self):
        for _ in range(OFFLINE // SMALL - 1):
            self.assertEqual(account(self.root, 'test', None, SMALL)['action'], 'WARN')
        self.log.write_bytes(b'bad json\n')
        self.assertEqual(self.check(SMALL)['action'], 'STOP')
        self.assertEqual(account(self.root, 'new', None)['used_mib'], 0)
        self.assertEqual(account(self.root, 'test', None, SMALL)['action'], 'STOP')

    def test_incomplete_and_truncated(self):
        self.append(text='x' * MIB)
        self.check()
        with self.log.open('ab') as f:
            f.write(b'{"type":"compacted"}')
        self.assertEqual(self.check()['mode'], 'ledger')
        self.log.write_bytes(b'')
        self.assertEqual(self.check()['used_mib'], 1)

    def test_log_appears_after_offline_preview(self):
        self.log.write_bytes(b'')
        self.assertEqual(self.check()['mode'], 'ledger')
        account(self.root, 'other', None, SMALL)
        self.append('compacted')
        result = account(self.root, 'other', self.log)
        self.assertEqual(result['mode'], 'history')
        self.assertGreaterEqual(result['used_mib'], SMALL / MIB)

    def test_concurrent_reservations(self):
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(self.check, [SMALL] * 8))
        self.assertEqual(len(results), 8)
        self.assertEqual(self.check()['used_mib'], 1)

    def test_preview_files(self):
        jpg = self.root / 'preview.jpg'
        jpg.write_bytes(b'x' * 3000)
        self.assertEqual(cost([jpg, jpg]), 2 * (5000 + 4096))
        jpg.write_bytes(b'x' * (BATCH + 1))
        with self.assertRaises(ValueError):
            cost([jpg])
        wav = self.root / 'score.wav'
        for seconds in (4, 5):
            with wave.open(str(wav), 'wb') as f:
                f.setparams((1, 2, 8000, 0, 'NONE', ''))
                f.writeframes(bytes(seconds * 16000))
            if seconds == 4:
                self.assertLess(cost([wav]), SMALL)
            else:
                with self.assertRaises(ValueError):
                    cost([wav])

    def test_checkpoint(self):
        chart = self.root / 'chart.csv'
        chart.write_text('point,winner\n1,\n', encoding='utf8')
        first = save(self.root, [chart], 'review', '1', 'inspect')
        chart.write_text('point,winner\n1,B\n', encoding='utf8')
        second = save(self.root, [chart], 'done', 'none', 'export')
        self.assertEqual(verify(first)['pending'], '1')
        self.assertEqual(verify(second)['next_step'], 'export')
        (second / '000-chart.csv').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            verify(second)
        self.assertEqual(verify(first)['stage'], 'review')
        with self.assertRaises(ValueError):
            save(self.root, [self.root / 'movie.mp4'], 'review', '1', 'inspect')


if __name__ == '__main__':
    unittest.main()
