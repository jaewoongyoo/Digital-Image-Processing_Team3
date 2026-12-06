"""Accelerating presentation must stay anchored to the song's judgement times."""
import unittest
from unittest.mock import patch

import numpy as np

from game.game_manager import GameManager
from interface.game_ui import draw, draw_hold_tail
from interface.note_motion import project_note, project_x
from interface.ui_theme import NOTE_APPROACH_SECONDS, NOTE_HORIZON_Y
from settings import HIT_Y


class NoteMotionTests(unittest.TestCase):
    def test_lanes_and_notes_converge_together_and_align_with_real_pads(self):
        for y in (NOTE_HORIZON_Y, 160, 280, 345, HIT_Y, 457):
            for lane in range(4):
                center = project_x(lane * 160 + 80, y)
                left, right = project_x(lane * 160, y), project_x((lane + 1) * 160, y)
                scale = project_note(0.)[1] if y >= HIT_Y else (right - left) / 160
                self.assertLess(left, center - 52 * scale)
                self.assertGreater(right, center + 52 * scale)
            self.assertEqual(project_x(320, y), 320)
        self.assertLess(project_x(640, NOTE_HORIZON_Y) - project_x(0, NOTE_HORIZON_Y), 300)
        for lane in range(4):
            self.assertEqual(project_x(lane * 160 + 80, HIT_Y), lane * 160 + 80)
            self.assertEqual(project_x(lane * 160 + 80, 479), lane * 160 + 80)

    def test_hold_energy_core_follows_slanted_lane_to_its_pad(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        draw_hold_tail(frame, 80, 100, HIT_Y)
        for y in (100, 200, 300, HIT_Y):
            self.assertGreater(int(frame[y, project_x(80, y)].max()), 150)
        self.assertEqual(int(frame[200, 80].max()), 0)

    def test_approach_accelerates_and_grows_without_changing_arrival(self):
        samples = [project_note(NOTE_APPROACH_SECONDS * (1 - i / 20)) for i in range(21)]
        self.assertAlmostEqual(samples[0][0], NOTE_HORIZON_Y)
        self.assertAlmostEqual(samples[-1][0], HIT_Y)
        self.assertAlmostEqual(samples[-1][1], 1.)
        steps = [b[0] - a[0] for a, b in zip(samples, samples[1:])]
        self.assertTrue(all(a < b for a, b in zip(steps, steps[1:])))
        self.assertTrue(all(a[1] < b[1] for a, b in zip(samples, samples[1:])))
        self.assertLess(samples[0][1], .5)

    def test_future_notes_stay_above_horizon_and_late_notes_continue_down(self):
        for seconds in (2., 10., 60., 3600.):
            self.assertLess(project_note(seconds)[0], NOTE_HORIZON_Y)
        late = [project_note(-i / 100) for i in range(21)]
        self.assertTrue(all(a[0] < b[0] for a, b in zip(late, late[1:])))
        self.assertTrue(all(52 * scale < 60 for _, scale in late))

    def test_all_note_types_share_depth_and_chord_endpoints_stay_aligned(self):
        notes = [dict(id=1, type='tap', lane=0, time=2.),
                 dict(id=2, type='hold', lane=1, time=2., duration=.8),
                 dict(id=3, type='chord', lanes=[2, 3], time=2.)]
        game = GameManager(notes)
        with patch('interface.game_ui.draw_note') as heads, \
             patch('interface.game_ui.draw_hold_tail') as tail:
            draw(np.zeros((480, 640, 3), np.uint8), game, 1., 'playing', [], 60, timestamp=1.)
        self.assertEqual(len(heads.call_args_list), 4)
        positions = [(call.args[1], call.args[2], call.args[4]) for call in heads.call_args_list]
        depth_y = project_note(1.)[0]
        self.assertEqual(sorted(x for x, _, _ in positions),
                         [project_x(x, depth_y) for x in (80, 240, 400, 560)])
        self.assertEqual(len({(y, scale) for _, y, scale in positions}), 1)
        self.assertEqual(tail.call_args.args[2:4],
                         (round(project_note(1.8)[0]), positions[0][1]))

    def test_active_hold_tail_reaches_pad_at_its_original_end_time(self):
        game = GameManager([dict(id=1, type='hold', lane=1, time=2., duration=1.)])
        game.hit(1, 2., kind='hold', hand='Left')
        for now in (2., 2.4, 2.9, 3.):
            with patch('interface.game_ui.draw_hold_tail') as tail:
                draw(np.zeros((480, 640, 3), np.uint8), game, now, 'playing', [], 60,
                     held_lanes={1}, timestamp=now)
            self.assertEqual(tail.call_args.args[2:4], (round(project_note(3. - now)[0]), HIT_Y))
        self.assertEqual(game.score, 0)  # Rendering never completes or scores the hold.


if __name__ == '__main__':
    unittest.main()
