import unittest
from scorecards import bind, draw_card
from PIL import ImageFont
from unittest.mock import patch


class Boards(unittest.TestCase):
    def setUp(self):
        self.points = [dict(point=p, server="A", games=[1,0], score=["15","0"],
                            winner="B", provisional=False, set="1", game=2, tiebreak=False)
                       for p in ["7","9"]]
        self.data = dict(format="tennis-scoreboard/1", points=self.points, names=["A","B"])
        self.blocks = [("warm",1),("7",2),("9",1)]

    def test_point_order(self):
        self.assertEqual(bind(self.data,self.blocks,1), [None]+self.points)
        for blocks in [self.blocks[::-1],self.blocks[1:],self.blocks[:2]]:
            with self.assertRaises(ValueError):
                bind(self.data,blocks,1)
        self.points[1]["provisional"] = True
        with self.assertRaises(ValueError):
            bind(self.data,self.blocks,1)
        self.assertEqual(bind(self.data,self.blocks,1,True)[2]["point"], "9")

    def test_only_visible_scores_change_card(self):
        default = ImageFont.load_default()
        if not hasattr(default, "font_variant"):
            self.skipTest("No scalable test font")
        with patch("scorecards.ImageFont.truetype", side_effect=lambda path,size: default.font_variant(size=size)):
            def card():
                return draw_card(["A","B"],self.points[0],[],"unused",1280,720)
            first = card()
            self.points[0]["winner"]="A"
            self.assertEqual(first,card())
            self.points[0]["score"]=["30","0"]
            self.assertNotEqual(first,card())
