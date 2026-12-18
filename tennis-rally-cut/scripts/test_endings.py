"""Regression checks for late net cuts and premature bounce cuts."""
import unittest
from flight import review_issue

class Endings(unittest.TestCase):
    def test_net_walk(self):
        row=dict(flight='no_track',outcome='net',event_s='3319.91',ball_evidence='中带挡下后落到网底')
        for cut in (3331.90,3330.45):
            self.assertTrue(review_issue(row,3312.34,cut).startswith('late'))
        self.assertEqual(review_issue(row,3312.34,3320.34),'')
    def test_bounce(self):
        row=dict(flight='motion',outcome='bounce',event_s='2478.99',ball_evidence='左边线反弹')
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
        row=dict(flight='high',outcome='bounce',event_s='5395.13',ball_evidence='反手挑高后落在网前并弹起')
        self.assertTrue(review_issue(row,5383.84,5393.45).startswith('early'))
        self.assertEqual(review_issue(row,5383.84,5395.55),'')
    def test_missing(self):
        row=dict(flight='no_track',status='ok',evidence='走动')
        self.assertTrue(review_issue(row,3312,3330))
        for label in ('other_ball','false_alarm','net'):
            self.assertTrue(review_issue(dict(row,outcome=label,ball_evidence='余球'),3312,3330))

if __name__=='__main__':
    unittest.main()
