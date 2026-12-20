"""Regression checks for late net cuts and premature bounce cuts."""
import unittest
from flight import review_issue

class Endings(unittest.TestCase):
    def test_net_walk(self):
        row=dict(response='clear',response_evidence='结果明确时对手已放弃回击', continuation='stopped',after_evidence='双方收拍且无有效回击',flight='no_track',outcome='net',event_s='3319.91',ball_evidence='中带挡下后落到网底')
        for cut in (3331.90,3330.45):
            self.assertTrue(review_issue(row,3312.34,cut).startswith('late'))
        self.assertEqual(review_issue(row,3312.34,3320.34),'')
    def test_bounce(self):
        row=dict(response='clear',response_evidence='结果明确时对手已放弃回击', continuation='stopped',after_evidence='双方收拍且无有效回击',flight='motion',outcome='bounce',event_s='2478.99',ball_evidence='左边线反弹')
        self.assertTrue(review_issue(row,2470,2478.85).startswith('early'))
        self.assertEqual(review_issue(row,2470,2479.45),'')
    def test_lob_at_top(self):
        from lobs import high_ball
        import numpy as np
        import cv2
        z=np.zeros((36,196,160,3),np.uint8)
        self.assertFalse(high_ball(z,18))
        for i,im in enumerate(z):
            cv2.circle(im,(50+i,int(.42*(i-18)**2)),3,(0,255,235),-1)
        self.assertTrue(high_ball(z,18))
        row=dict(response='clear',response_evidence='结果明确时对手已放弃回击', continuation='stopped',after_evidence='双方收拍且无有效回击',flight='high',outcome='bounce',event_s='5395.13',ball_evidence='反手挑高后落在网前并弹起')
        self.assertTrue(review_issue(row,5383.84,5393.45).startswith('early'))
        self.assertEqual(review_issue(row,5383.84,5395.55),'')
    def test_tight_endings(self):
        for start,old,event,new,outcome in [
            (802.42,807.185,807.83,808.355,'net'),
            (1078.83,1094.91,1094.96,1095.55,'bounce'),
            (1123.61,1129.125,1129.13,1129.595,'offscreen')]:
            row=dict(response='clear',response_evidence='结果明确时对手已放弃回击', flight='no_track',outcome=outcome,event_s=event,
                     ball_evidence='沿球路看反弹或侧边出画',continuation='stopped',
                     after_evidence='另一方放下球拍，无回击')
            for t in (old,event+.30):
                self.assertTrue(review_issue(row,start,t).startswith('early'))
            self.assertEqual(review_issue(row,start,new),'')
    def test_soft_pickup(self):
        row=dict(response='clear',response_evidence='结果明确时对手已放弃回击', flight='no_track',outcome='bounce',kind='end',
                 event_s=1147.8,ball_evidence='假设前一落点成立')
        self.assertEqual(review_issue(row,1142.01,1148.28),'continuation unchecked')
        row.update(continuation='live',after_evidence='上步捞球后双方继续对打')
        self.assertEqual(review_issue(row,1142.01,1148.28),'rally continues')
        row.update(event_s=1153.77,ball_evidence='最后一拍回到网前落下',
                   continuation='stopped',after_evidence='远端走开，近端收拍上前')
        self.assertEqual(review_issue(row,1142.01,1154.26),'')
        self.assertTrue(review_issue(dict(row,after_evidence=' '),1142.01,1154.26))
        self.assertTrue(review_issue(dict(row,kind='serve'),1142.01,1154.26))
        self.assertEqual(review_issue(dict(row,kind='serve',continuation='retry'),
                                      1142.01,1154.26),'')
    def test_last_attempt(self):
        # An ordinary half-second after the first bounce is insufficient.
        for response,bounce,old,resolved,new in [
            ('reach',10.06,10.65,10.78,11.31),
            ('obscured',20.12,20.705,21.39,21.93),
            ('chase',30.30,30.89,31.57,32.10)]:
            with self.subTest(response=response):
                row=dict(flight='no_track',outcome='bounce',event_s=bounce,
                         ball_evidence='进攻球弹起',continuation='stopped',
                         after_evidence='随后双方走开',response=response,
                         response_evidence='最后一次救球未能回过网',resolved_s=resolved)
                for cut in (old,resolved+.25):
                    self.assertTrue(review_issue(row,0,cut).startswith('early'))
                self.assertEqual(review_issue(row,0,new),'')
                self.assertTrue(review_issue(row,0,new+1).startswith('late'))
                for value in ('',None,'nan','inf',-1):
                    self.assertTrue(review_issue(dict(row,resolved_s=value),0,new))
                for key in ('response','resolved_s','response_evidence'):
                    self.assertTrue(review_issue({k:v for k,v in row.items() if k!=key},0,new))
                self.assertTrue(review_issue(dict(row,response='clear'),0,new))
                self.assertTrue(review_issue(dict(row,continuation='live'),0,new))
    def test_receiver_stops_before_ball(self):
        row=dict(flight='motion',outcome='second_bounce',event_s=10,
                 ball_evidence='二跳',continuation='stopped',after_evidence='走开',
                 response='chase',response_evidence='收拍放弃',resolved_s=9.3)
        self.assertTrue(review_issue(row,0,9.8).startswith('early'))
        self.assertEqual(review_issue(row,0,10.5),'')
        self.assertTrue(review_issue(dict(row,response='clear',resolved_s='',
                                          response_evidence=' '),0,10.5))
    def test_missing(self):
        row=dict(response='clear',response_evidence='结果明确时对手已放弃回击', continuation='stopped',after_evidence='双方收拍且无有效回击',flight='no_track',status='ok',evidence='走动')
        self.assertTrue(review_issue(row,3312,3330))
        for label in ('other_ball','false_alarm','net'):
            self.assertTrue(review_issue(dict(row,outcome=label,ball_evidence='余球'),3312,3330))


class BoundaryChecks(unittest.TestCase):
    def test_live_ball_regressions(self):
        from flight import boundary_issue
        # Start, original cut, final stroke, result, reaction, revised cut.
        cases=[
            (4902.67,4907.84,4907.43,4909.25,None,4909.78,'second_bounce',{}),
            (5493.59,5495.91,5494.83,5495.92,5496.14,5496.67,'bounce',
             dict(kind='serve',continuation='retry',serve_result='bounce',
                  serve_result_s=5495.92,serve_evidence='网带上方弹高，落地后回升')),
            (5804.37,5810.70,5809.98,5810.98,None,5811.50,'net',{}),
            (5934.47,5945.77,5946.28,5948.13,5948.78,5949.27,'offscreen',
             dict(exit_edge='left'))]
        for start,old,hit,event,react,new,result,extra in cases:
            with self.subTest(old=old):
                r=dict(kind='end',flight='no_track',outcome=result,event_s=event,
                       continuation='stopped',ball_evidence='沿最后一拍追到结果',
                       after_evidence='双方停止对打',response='chase' if react else 'clear',
                       response_evidence='接球者未再救回',resolved_s=react or '',
                       last_hit_s=hit,last_live_s=event-.04,hit_evidence='原帧确认最后出球方向',
                       followup='dead',followup_evidence='排除后续有效回击')
                r.update(extra)
                self.assertTrue(boundary_issue(r,start,old))
                self.assertEqual(boundary_issue(r,start,new),'')
                for state in ('return','reentry','airborne','unclear',''):
                    self.assertTrue(boundary_issue(dict(r,followup=state),start,new))
                for field in ('last_hit_s','last_live_s','hit_evidence','followup_evidence',*extra):
                    self.assertTrue(boundary_issue(dict(r,**{field:''}),start,new))
                # A plausible but incorrect earlier event used to pass.
                legacy=dict(r,event_s=old-.54,response='clear',resolved_s='')
                self.assertEqual(review_issue(legacy,start,old),'')
                self.assertTrue(boundary_issue(legacy,start,old))
                for bad in ('nan','inf',hit-.1,event+.1):
                    self.assertTrue(boundary_issue(dict(r,last_live_s=bad),start,new))
                if result=='offscreen':
                    self.assertTrue(boundary_issue(dict(r,exit_edge='player'),start,new))
                if r['kind']=='serve':
                    for value in ('net_tape','unknown',''):
                        self.assertTrue(boundary_issue(dict(r,serve_result=value),start,new))
                    for value in ('nan','inf',start,event+.1):
                        self.assertTrue(boundary_issue(dict(r,serve_result_s=value),start,new))

    def test_local_review_includes_retries(self):
        import ends,sys,tempfile,contextlib,io
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)
            cuts=folder/'cuts.csv'
            cuts.write_text('point,start,end\n12,0,2\n12,4,7\n12,9,12\n13,13,16\n')
            for option,count in [('--points',3),('--end-points',1)]:
                argv=['ends',str(cuts),str(cuts),str(folder),option,'12','--check']
                with patch.object(sys,'argv',argv),contextlib.redirect_stderr(io.StringIO()) as log:
                    with self.assertRaises(SystemExit): ends.main()
                self.assertIn(f'{count} unconfirmed cuts',log.getvalue())
                self.assertEqual(log.getvalue().count('12/serve'),count-1)

if __name__=='__main__':
    unittest.main()
