import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from prifus.chrome import SWP_NOACTIVATE, SWP_NOSIZE, SWP_NOZORDER, bind_window_drag, resize_hit


MOVE_FLAGS = SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE


class WindowDragTests(unittest.TestCase):
    def setUp(self):
        self.window = Mock()
        self.window.state.return_value = "normal"
        rect = patch("prifus.chrome.window_rect")
        self.addCleanup(rect.stop)
        self.rect = rect.start()
        self.rect.return_value = SimpleNamespace(left=200, top=100)
        position = patch("prifus.chrome.set_window_pos")
        self.addCleanup(position.stop)
        self.position = position.start()
        header, title = Mock(), Mock()
        with patch("prifus.chrome.window_handle", return_value=42):
            bind_window_drag(self.window, header, title)
        self.header = dict(args for args, _ in header.bind.call_args_list)
        self.title = dict(args for args, _ in title.bind.call_args_list)

    def test_drag_updates_position_until_release(self):
        self.title["<ButtonPress-1>"](SimpleNamespace(x_root=240, y_root=120))
        self.title["<B1-Motion>"](SimpleNamespace(x_root=300, y_root=160))
        self.title["<B1-Motion>"](SimpleNamespace(x_root=-60, y_root=90))
        self.title["<ButtonRelease-1>"](None)
        self.title["<B1-Motion>"](SimpleNamespace(x_root=60, y_root=70))
        self.assertEqual(self.position.call_args_list, [
            call(42, 260, 140, MOVE_FLAGS), call(42, -100, 70, MOVE_FLAGS),
        ])

    def test_dragging_a_maximized_window_keeps_its_anchor(self):
        self.window.state.return_value = "zoomed"
        self.window.winfo_rooty.return_value = 100
        self.rect.side_effect = [
            SimpleNamespace(left=0, top=92, right=1600),
            SimpleNamespace(left=200, top=100, right=1000),
        ]
        self.header["<ButtonPress-1>"](SimpleNamespace(x_root=800, y_root=120))
        self.position.assert_not_called()
        self.header["<B1-Motion>"](SimpleNamespace(x_root=840, y_root=155))
        self.header["<B1-Motion>"](SimpleNamespace(x_root=850, y_root=155))
        self.assertEqual(self.window.state.call_args_list, [call(), call("normal")])
        self.assertEqual(self.position.call_args_list, [
            call(42, 440, 135, MOVE_FLAGS), call(42, 450, 135, MOVE_FLAGS),
        ])


class ResizeTests(unittest.TestCase):
    def test_edges_and_corners_on_a_monitor_left_of_primary(self):
        rect = SimpleNamespace(left=-900, top=-100, right=-100, bottom=600)
        for x, y, expected in (
            (-898, 100, 10), (-103, 100, 11), (-500, -98, 12), (-500, 597, 15),
            (-896, -96, 13), (-105, -96, 14), (-896, 595, 16), (-105, 595, 17),
            (-895, -95, None), (-500, 100, None), (-100, 100, None),
        ):
            with self.subTest(x=x, y=y):
                self.assertEqual(resize_hit(rect, x, y), expected)
