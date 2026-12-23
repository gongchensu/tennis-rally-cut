import csv
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from starts import check_highlights, issue, review_id

class ServeReview(unittest.TestCase):
    def test_point96(self):
        fake=dict(flag='foreground',context='近端横穿，远端收球',action='ball_return',status='ok')
        self.assertTrue(issue(fake,4500.64,4504.15))
        actual=dict(flag='normal',action='serve',server='far',release_s='4508.48',hit_s='4509.30',
                    direction='toward_receiver',evidence='远端抛球举拍，击向近端右区',status='ok')
        self.assertFalse(issue(actual,4507.64,4515.50))
        self.assertTrue(issue(actual,4500.64,4504.15))
        for delta in [dict(hit_s=''),dict(flag='foreground'),dict(direction='toward_server'),dict(release_s='4509.31')]:
            self.assertTrue(issue(dict(actual,**delta),4507.64,4515.50))

class HighlightReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder / 'match.mp4'
        self.source.touch()
        self.full = self.folder / 'match.csv'
        self.full.write_text('回合编号,start,end\n7,1,4\n7,7,12\n9,20,35\n', encoding='utf-8')
        self.rows = [dict(point='9',start=20,end=35), dict(point='7',start=1,end=4),
                     dict(point='7',start=7,end=12)]
        self.reviews = []
        for row, nxt in zip(self.rows, [None, 7., None]):
            start, end = float(row['start']), float(row['end'])
            key = review_id(self.source, row['point'], start, end, nxt)
            self.reviews.append(dict(id=key, flag='normal', server='far', status='ok',
                action='underarm' if start == 7 else 'serve', release_s=start+.3,
                hit_s=start+1, direction='toward_receiver', evidence='远端发向近端'))

    def verify(self, rows):
        with (self.folder/'starts.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=self.reviews[0])
            writer.writeheader()
            writer.writerows(self.reviews)
        check_highlights(self.source, rows, self.full, self.folder)

    def test_reorder_whole_points_only(self):
        self.verify(self.rows)
        self.verify([{'全回合编号':'9','start':20,'end':35}])
        for rows in (self.rows[::2], self.rows[:2], self.rows[::-1], [dict(self.rows[0],point='8')]):
            with self.assertRaises(ValueError):
                self.verify(rows)

    def test_mid_rally_and_shortened_result(self):
        for changes in (dict(start=25.67), dict(start=25.1), dict(end=32)):
            with self.assertRaisesRegex(ValueError,'excludes'):
                self.verify([dict(self.rows[0],**changes)])

    def test_render_stops_before_encoding(self):
        output = self.folder / '进攻集锦.mp4'
        render = Path(__file__).with_name('render.py')
        cmd = [sys.executable, render, self.source, self.full, output]
        for extra, message in [([], '--highlights FULL_CSV STARTS_DIR'),
                               (['--highlights',self.full,self.folder], 'starts.csv')]:
            result = subprocess.run(cmd+extra, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(message, result.stderr)
            self.assertFalse(output.exists())

    def test_pending_or_stale_evidence(self):
        original = self.reviews[0]
        for changes in (dict(status='pending'), dict(action='practice_feed'),
                        dict(release_s=20.1), dict(hit_s=36), dict(evidence='')):
            self.reviews[0] = dict(original,**changes)
            with self.assertRaises(ValueError):
                self.verify(self.rows)
        self.reviews[0] = original
        with self.assertRaises(ValueError):
            self.verify([dict(self.rows[0],start=19)])
        self.source.write_bytes(b'new source')
        with self.assertRaises(ValueError):
            self.verify(self.rows)

if __name__=='__main__':unittest.main()
