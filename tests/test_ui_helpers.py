"""Kutu çizme işlemlerini Streamlit çalıştırmadan denetler."""

import unittest

from src.ui_helpers import box_from_corners, click_event_id, is_new_click, scale_click


class UIHelperTests(unittest.TestCase):
    def test_corner_order_does_not_change_the_box(self):
        expected = [3, 5, 12, 10]
        for first, second in (((3, 5), (15, 15)), ((15, 15), (3, 5)), ((15, 5), (3, 15)), ((3, 15), (15, 5))):
            with self.subTest(first=first, second=second):
                self.assertEqual(box_from_corners(first, second, 30, 20), expected)

    def test_click_scales_each_axis_to_original_pixels(self):
        event = {"x": 101, "y": 77, "width": 400, "height": 300}
        self.assertEqual(scale_click(event, 1000, 600), (252, 154))
        self.assertEqual(scale_click(event, 400, 300), (101, 77))
        with self.assertRaises(ValueError):
            scale_click({**event, "height": 0}, 1000, 600)

    def test_box_is_clipped_to_image_boundaries(self):
        self.assertEqual(box_from_corners((-10, -5), (24, 15), 20, 12), [0, 0, 20, 12])
        self.assertIsNone(box_from_corners((21, 0), (28, 10), 20, 12))

    def test_small_boxes_are_rejected_after_clipping(self):
        self.assertIsNone(box_from_corners((0, 0), (3, 8), 20, 20))
        self.assertIsNone(box_from_corners((0, 0), (8, 3), 20, 20))
        self.assertIsNone(box_from_corners((-5, 0), (3, 8), 20, 20))
        self.assertEqual(box_from_corners((0, 0), (4, 4), 20, 20), [0, 0, 4, 4])

    def test_repeated_value_is_ignored_but_new_click_at_same_point_is_accepted(self):
        event = {"x": 10, "y": 12, "width": 100, "height": 80, "unix_time": 123}
        self.assertTrue(is_new_click(event, None))
        previous = click_event_id(event)
        self.assertFalse(is_new_click(event.copy(), previous))
        self.assertTrue(is_new_click({**event, "unix_time": 124}, previous))
        self.assertFalse(is_new_click(None, previous))
        without_time = {key: value for key, value in event.items() if key != "unix_time"}
        self.assertFalse(is_new_click(without_time.copy(), click_event_id(without_time)))
