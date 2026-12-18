import unittest
from starts import issue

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
if __name__=='__main__':unittest.main()
