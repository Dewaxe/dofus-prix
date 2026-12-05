import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call

from dofus_prix.chrome import bind_window_drag


class WindowDragTests(unittest.TestCase):
    def setUp(self):
        self.window = Mock()
        self.window.state.return_value = "normal"
        self.window.winfo_x.return_value = 200
        self.window.winfo_y.return_value = 100
        header, title = Mock(), Mock()
        bind_window_drag(self.window, header, title)
        self.header = dict(args for args, _ in header.bind.call_args_list)
        self.title = dict(args for args, _ in title.bind.call_args_list)

    def test_drag_updates_position_until_release(self):
        self.title["<ButtonPress-1>"](SimpleNamespace(x_root=240, y_root=120))
        self.title["<B1-Motion>"](SimpleNamespace(x_root=300, y_root=160))
        self.title["<B1-Motion>"](SimpleNamespace(x_root=-60, y_root=90))
        self.title["<ButtonRelease-1>"](None)
        self.title["<B1-Motion>"](SimpleNamespace(x_root=60, y_root=70))
        self.assertEqual(self.window.geometry.call_args_list, [call("+260+140"), call("+-100+70")])

    def test_dragging_a_maximized_window_keeps_its_anchor(self):
        self.window.state.return_value = "zoomed"
        self.window.winfo_x.return_value = 0
        self.window.winfo_width.side_effect = [1600, 800]
        self.header["<ButtonPress-1>"](SimpleNamespace(x_root=800, y_root=120))
        self.window.geometry.assert_not_called()
        self.header["<B1-Motion>"](SimpleNamespace(x_root=840, y_root=155))
        self.window.state.assert_called_with("normal")
        self.window.geometry.assert_called_once_with("+440+135")
