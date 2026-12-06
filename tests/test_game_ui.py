"""Presentation contracts: show real results without altering gameplay."""
import copy
import unittest
from unittest.mock import patch

import numpy as np

from game.game_manager import GameManager
from interface.game_ui import PadEffects, draw


class GameUITests(unittest.TestCase):
    def test_input_light_does_not_claim_success_or_get_erased_by_miss(self):
        game, effects = GameManager([dict(id=1, type='tap', lane=1, time=1.)]), PadEffects()
        effects.input(1, 1.3)
        game.update(1.3, None)
        effects.observe(game, 1.3)
        self.assertGreater(effects.strengths(1.3)[1], 0)
        self.assertLess(effects.strengths(1.3)[1], 1)
        self.assertEqual(effects.verdict, 'MISS')
        self.assertEqual(game.score, 0)
        self.assertEqual(effects.strengths(1.5)[1], 0)
        self.assertGreater(effects.strengths(1.5, input_lanes={1})[1], 0)
        effects.clear()
        self.assertEqual(effects.strengths(1.5), [0.] * 4)


    def test_hold_and_partial_chord_never_emit_success_early(self):
        for note, first_lane in (
            (dict(id=1, type='hold', lane=1, time=1., duration=.3), 1),
            (dict(id=1, type='chord', lanes=[0, 3], time=1.), 0),
        ):
            with self.subTest(kind=note['type']):
                game, effects = GameManager([note]), PadEffects()
                effects.observe(game, 0)
                game.hit(first_lane, 1.)
                effects.trigger(first_lane, 1.)
                effects.observe(game, 1.)
                self.assertEqual(game.score, 0)
                self.assertIsNone(effects.verdict)
                self.assertEqual(effects.bursts, [])
                self.assertEqual(effects.strengths(1.)[first_lane], 1.)
                if note['type'] == 'hold':
                    game.update(1.15, first_lane)
                    game.update(1.3, first_lane)
                else:
                    self.assertEqual(game.pending_chord_ids, {1})
                    game.hit(3, 1.05)
                effects.observe(game, 1.3)
                self.assertEqual(effects.score_delta, 600)
                self.assertEqual(effects.verdict, 'PERFECT')
                self.assertEqual(len(effects.bursts), 1)
                effects.observe(game, 1.31)
                self.assertEqual(len(effects.bursts), 1)

    def test_results_preserve_individual_grades_in_one_frame(self):
        game = GameManager([dict(id=1, type='tap', lane=0, time=1.),
                            dict(id=2, type='tap', lane=1, time=1.4)])
        effects = PadEffects()
        effects.observe(game, 0)
        game.hit(0, 1.)
        game.update(1.7, None)
        effects.observe(game, 1.7)
        self.assertEqual([event['grade'] for event in game.judgements], ['PERFECT', 'MISS'])
        self.assertEqual(effects.verdict, 'MISS')
        self.assertEqual(effects.score_delta, 0)
        self.assertEqual([event[2] for event in effects.bursts], ['tap', 'MISS'])

    def test_effects_expire_and_reset_without_changing_hold_brightness(self):
        effects = PadEffects()
        effects.trigger(0, 1.)
        self.assertAlmostEqual(effects.strengths(1.15)[0], .5)
        self.assertEqual(effects.strengths(1.31)[0], 0)
        self.assertEqual(effects.strengths(1.31, {2})[2], 1)
        effects.clear()
        self.assertEqual(effects.strengths(1.31), [0.] * 4)
        self.assertEqual(effects.bursts, [])
        self.assertIsNone(effects.verdict)

    def test_render_all_screens_without_mutating_game_or_camera(self):
        game = GameManager([dict(id=1, type='tap', lane=0, time=1.),
                            dict(id=2, type='hold', lane=1, time=2., duration=1.),
                            dict(id=3, type='chord', lanes=[0, 3], time=4.)])
        frame = np.full((480, 640, 3), 150, dtype=np.uint8)
        before = copy.deepcopy(game.__dict__)
        hands = [dict(label='Left', center=(110, 310), shape='OPEN',
                      landmarks=[(100 + i * 2, 260 + i * 4) for i in range(21)])]
        before_hands = copy.deepcopy(hands)
        for state in ('ready', 'countdown', 'playing', 'result'):
            with self.subTest(state=state):
                rendered = draw(frame, game, -.5, state, hands, 60, PadEffects(), timestamp=1.,
                                camera_status='live')
                self.assertEqual(rendered.shape, (480, 640, 3))
                self.assertEqual(rendered.dtype, np.uint8)
                self.assertGreater(np.std(rendered), 10)
        np.testing.assert_array_equal(frame, 150)
        self.assertEqual(game.__dict__, before)
        self.assertEqual(hands, before_hands)

    def test_hand_ready_badge_requires_detector_state_and_camera(self):
        game = GameManager([])
        hand = dict(label='Left', center=(80, 180), shape='OPEN')
        with patch('interface.game_ui.draw_hands') as markers:
            draw(np.zeros((480, 640, 3), np.uint8), game, 0, 'ready', [hand], 60,
                 timestamp=1., camera_status='live', ready_hands={'Left'})
            self.assertEqual(markers.call_args.args[1:], ([hand], {'Left'}))
            draw(np.zeros((480, 640, 3), np.uint8), game, 0, 'ready', [hand], 60,
                 timestamp=1., camera_status='unavailable')
            self.assertEqual(markers.call_args.args[1], [])


if __name__ == '__main__':
    unittest.main()
