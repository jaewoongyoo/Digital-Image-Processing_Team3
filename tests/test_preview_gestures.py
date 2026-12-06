import unittest

from game.game_manager import GameManager
from tools.preview_gestures import MotionPreview


def hand(y, shape='OPEN'):
    return dict(label='Left', center=(80, y), shape=shape)


class MotionPreviewTests(unittest.TestCase):
    def test_real_strike_counts_once_and_can_score_a_matching_note(self):
        preview = MotionPreview()
        game = GameManager([dict(id=1, type='tap', lane=0, time=1.)])
        preview.update([hand(310)], .9)
        self.assertEqual(preview.status(hand(310), .9), 'READY - strike down')
        actions, _ = preview.update([hand(445)], 1.)
        self.assertEqual(actions, [('tap', 0, 'Left')])
        self.assertTrue(game.hit(actions[0][1], 1., kind=actions[0][0], hand=actions[0][2]))
        self.assertEqual(game.score, 300)
        self.assertEqual(preview.hit_counts, {'Left': 1})
        self.assertTrue(preview.status(hand(445), 1.4).startswith('HIT DETECTED'))
        self.assertFalse(preview.status(hand(445), 1.7).startswith('HIT DETECTED'))
        self.assertEqual(preview.update([hand(450)], 1.1)[0], [])
        self.assertEqual(preview.hit_counts, {'Left': 1})

    def test_lane_presence_slow_movement_and_long_frame_gaps_are_not_hits(self):
        for observations in (
            [(hand(420), 0.), (hand(445), .05)],
            [(hand(y), index * .1) for index, y in enumerate(range(310, 431, 20))],
            [(hand(310), 0.), (hand(445), .2)],
            [(hand(310), 0.), (hand(445, 'FIST'), .1)],
        ):
            with self.subTest(observations=observations):
                preview = MotionPreview()
                for pose, timestamp in observations:
                    preview.update([pose], timestamp)
                self.assertEqual(preview.hit_counts, {})

    def test_brief_tracking_loss_preserves_ready_but_long_loss_requires_rearming(self):
        preview = MotionPreview()
        preview.update([hand(310)], 0.)
        preview.update([], .03)
        self.assertEqual(preview.update([hand(445)], .06)[0], [('tap', 0, 'Left')])
        preview.update([hand(310)], .1)
        self.assertEqual(preview.update([hand(445)], .15)[0], [('tap', 0, 'Left')])
        preview.update([hand(310)], .2)
        preview.update([], .25)
        self.assertEqual(preview.update([hand(445)], .4)[0], [])
