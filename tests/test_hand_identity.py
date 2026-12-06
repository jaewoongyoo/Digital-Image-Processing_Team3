import unittest

from game.game_manager import GameManager
from gesture.gesture_detector import HandMotionDetector
from vision.hand_identity import HandIdentityTracker


def observation(label, x, y=300, shape='OPEN', score=.9):
    return dict(reported_label=label, handedness_score=score, center=(x, y), shape=shape)


class HandIdentityTests(unittest.TestCase):
    def test_label_flip_during_downstroke_still_hits(self):
        identities, detector = HandIdentityTracker(), HandMotionDetector()
        detector.update(identities.update([observation('Left', 80)], 0.), 0.)
        hands = identities.update([observation('Right', 80, 445)], .1)
        self.assertEqual(hands[0]['label'], 'Left')
        self.assertEqual(hands[0]['reported_label'], 'Right')
        self.assertEqual(detector.update(hands, .1)[0], [('tap', 0, 'Left')])

    def test_reordered_detections_and_identical_raw_labels_keep_two_hands(self):
        identities = HandIdentityTracker()
        identities.update([observation('Left', 80), observation('Right', 560)], 0.)
        hands = identities.update([observation('Left', 550), observation('Left', 90)], .03)
        self.assertEqual([hand['label'] for hand in hands], ['Right', 'Left'])

    def test_two_new_hands_with_same_raw_label_get_distinct_slots(self):
        identities = HandIdentityTracker()
        hands = identities.update([observation('Left', 80), observation('Left', 560)], 0.)
        self.assertEqual([hand['label'] for hand in hands], ['Left', 'Right'])

    def test_crossing_hands_follow_motion_rather_than_detection_order(self):
        identities = HandIdentityTracker()
        identities.update([observation('Left', 250), observation('Right', 390)], 0.)
        identities.update([observation('Left', 290), observation('Right', 350)], .05)
        hands = identities.update([observation('Left', 310), observation('Right', 330)], .10)
        self.assertEqual([hand['label'] for hand in hands], ['Right', 'Left'])

    def test_brief_loss_retains_identity_but_reports_no_missing_hand(self):
        identities = HandIdentityTracker()
        identities.update([observation('Left', 80)], 0.)
        self.assertEqual(identities.update([], .04), [])
        hands = identities.update([observation('Right', 80, 400)], .1)
        self.assertEqual(hands[0]['label'], 'Left')

    def test_long_loss_reacquires_fresh_identity(self):
        identities = HandIdentityTracker()
        identities.update([observation('Left', 80)], 0.)
        self.assertEqual(identities.update([], .3), [])
        self.assertEqual(identities.update([observation('Right', 560)], .31)[0]['label'], 'Right')

    def test_far_replacement_never_inherits_active_holds_slot(self):
        identities = HandIdentityTracker()
        identities.update([observation('Left', 80)], 0.)
        hands = identities.update([observation('Left', 560)], .03)
        self.assertEqual(hands[0]['label'], 'Right')

    def test_overlapping_ambiguous_hands_do_not_exchange_hold_identity(self):
        identities = HandIdentityTracker()
        identities.update([observation('Left', 300), observation('Right', 340)], 0.)
        self.assertEqual(identities.update([observation('Left', 320),
                                            observation('Right', 320)], .03), [])

    def test_short_missing_hand_does_not_occupy_other_hands_slot(self):
        identities = HandIdentityTracker()
        identities.update([observation('Left', 80), observation('Right', 560)], 0.)
        hands = identities.update([observation('Left', 550)], .05)
        self.assertEqual([hand['label'] for hand in hands], ['Right'])

    def test_label_flicker_keeps_hold_and_chord_judgements_valid(self):
        identities = HandIdentityTracker()
        identities.update([observation('Left', 80, 400), observation('Right', 560, 300)], 0.)
        game = GameManager([dict(id=1, type='hold', lane=0, time=1., duration=.3)])
        game.hit(0, 1., kind='hold', hand='Left')
        for stamp in (.1, .2, .3):
            hands = identities.update([observation('Right', 80, 400, 'FIST'),
                                       observation('Left', 560, 300)], stamp)
            held = {hand['label']: hand['center'][0] // 160 for hand in hands if hand['shape'] == 'FIST'}
            game.update(1. + stamp, held.get(game.active['hand']))
        self.assertEqual(game.success['hold'], 1)
        game = GameManager([dict(id=1, type='chord', lanes=[0, 3], time=1.)])
        for hand in hands:
            game.hit(hand['center'][0] // 160, 1., kind='tap', hand=hand['label'])
        self.assertEqual(game.success['chord'], 1)


class StrikeWindowTests(unittest.TestCase):
    def test_deceleration_near_pad_does_not_erase_downstroke(self):
        detector = HandMotionDetector()
        for y, stamp in ((310, 0.), (420, .05)):
            detector.update([dict(label='Left', center=(80, y), shape='OPEN')], stamp)
        actions, _ = detector.update([dict(label='Left', center=(80, 430), shape='OPEN')], .15)
        self.assertEqual(actions, [('tap', 0, 'Left')])

    def test_old_speed_or_upward_bounce_cannot_trigger_a_hit(self):
        for frames in (((310, 0.), (420, .05), (421, .16), (426, .26)),
                       ((310, 0.), (420, .05), (410, .10), (426, .20))):
            detector = HandMotionDetector()
            for y, stamp in frames:
                actions, _ = detector.update([dict(label='Left', center=(80, y), shape='OPEN')], stamp)
            self.assertEqual(actions, [])
