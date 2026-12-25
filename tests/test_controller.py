from __future__ import annotations

import unittest

from bridge.controller import (
    ClaudeAppController,
    ControllerError,
    Element,
    _find_input,
    _find_button,
    _assistant_reply,
    _choose_window,
    _element_from_raw,
)


class FakeCua:
    def __init__(self, states):
        self.states = states
        self.calls = []
        self.index = 0

    def list_windows(self, on_screen_only=False):
        return [
            {
                "window_id": 11,
                "pid": 222,
                "app_name": "Claude",
                "title": "Claude",
                "bounds": {"x": 0, "y": 0, "width": 1200, "height": 900},
                "z_index": 1,
                "is_on_screen": True,
            }
        ]

    def get_window_state(self, pid, window_id, **kwargs):
        state = self.states[min(self.index, len(self.states) - 1)]
        self.index += 1
        return state

    def type_text(self, pid, window_id, text, **kwargs):
        self.calls.append(("type_text", text))

    def press_key(self, pid, window_id, key, **kwargs):
        self.calls.append(("press_key", key))

    def click(self, pid, window_id, **kwargs):
        self.calls.append(("click", kwargs))


def state(elements, snapshot_id="s00000001"):
    return {"snapshot_id": snapshot_id, "elements": elements}


def el(index, role, label="", value="", parent=0, h=40, token=None):
    return {
        "element_index": index,
        "element_token": token or f"tok{index}",
        "role": role,
        "label": label,
        "value": value,
        "actions": ["press"],
        "frame": {"x": 0, "y": 0, "w": 800, "h": h},
        "parent_index": parent,
    }


class ControllerTests(unittest.TestCase):
    def test_find_input_prefers_labeled_empty_box(self):
        elements = [
            Element(1, "t1", "button", "New chat", "", (), {"w": 100, "h": 30}, None),
            Element(2, "t2", "textare", "Message", "", (), {"w": 800, "h": 80}, 0),
        ]
        self.assertEqual(_find_input(elements).index, 2)

    def test_choose_window_prefers_project_title(self):
        windows = [
            {
                "window_id": 1,
                "pid": 10,
                "app_name": "Claude",
                "title": "Old chat — Claude",
                "z_index": 9,
                "is_on_screen": True,
                "bounds": {},
            },
            {
                "window_id": 2,
                "pid": 10,
                "app_name": "Claude",
                "title": "Kairos Bridge — Claude",
                "z_index": 1,
                "is_on_screen": True,
                "bounds": {},
            },
        ]
        win = _choose_window(windows, "Claude", "Kairos Bridge")
        self.assertEqual(win.window_id, 2)

    def test_choose_window_rejects_missing_project(self):
        windows = [
            {
                "window_id": 1,
                "pid": 10,
                "app_name": "Claude",
                "title": "Old chat — Claude",
                "z_index": 9,
                "is_on_screen": True,
                "bounds": {},
            }
        ]
        with self.assertRaises(ControllerError):
            _choose_window(windows, "Claude", "Kairos Bridge")

    def test_assistant_reply_prefers_heading_over_page_chrome(self):
        elements = [
            el(
                1,
                "statictext",
                "John’s MacBook Air, Connected\nComputer actions available",
                "John’s MacBook Air, Connected\nComputer actions available",
                parent=0,
                h=40,
            ),
            el(
                2,
                "heading",
                "Claude responded: TOOL-OK",
                "Claude responded: TOOL-OK",
                parent=1,
                h=20,
            ),
        ]
        self.assertEqual(
            _assistant_reply(
                [_element_from_raw(e) for e in elements],
                set(),
                "Reply with exactly: TOOL-OK",
            ),
            "TOOL-OK",
        )

    def test_assistant_reply_uses_newest_heading(self):
        elements = [
            el(1, "heading", "Claude responded: TOOL-OK-4", "Claude responded: TOOL-OK-4"),
            el(2, "heading", "Claude responded: TOOL-OK-5", "Claude responded: TOOL-OK-5"),
        ]
        self.assertEqual(
            _assistant_reply(
                [_element_from_raw(e) for e in elements],
                set(),
                "Reply with exactly: TOOL-OK-5",
            ),
            "TOOL-OK-5",
        )

    def test_ask_returns_short_reply(self):
        states = [
            state([el(1, "textare", "Message", "", parent=0, h=80)]),
            state(
                [
                    el(1, "textare", "Message", "2+2?", parent=0, h=80),
                    el(2, "heading", "Claude responded: 4", "Claude responded: 4"),
                ],
                "s00000003",
            ),
            state(
                [
                    el(1, "textare", "Message", "2+2?", parent=0, h=80),
                    el(2, "heading", "Claude responded: 4", "Claude responded: 4"),
                ],
                "s00000004",
            ),
        ]
        cua = FakeCua(states)
        ctrl = ClaudeAppController(
            cua, poll_sec=0.001, stable_polls=2, timeout_sec=2
        )
        self.assertEqual(ctrl.ask("2+2?"), "4")

    def test_ask_types_presses_enter_and_returns_stable_reply(self):
        states = [
            state(
                [
                    el(1, "textare", "Message", "", parent=0, h=80),
                    el(2, "button", "Send", "", parent=0, h=30),
                ]
            ),
            state(
                [
                    el(1, "textare", "Message", "hello", parent=0, h=80),
                    el(2, "text", "assistant", "Hello there, this is a test reply.", parent=1, h=60),
                ],
                "s00000003",
            ),
            state(
                [
                    el(1, "textare", "Message", "hello", parent=0, h=80),
                    el(2, "text", "assistant", "Hello there, this is a test reply.", parent=1, h=60),
                ],
                "s00000004",
            ),
        ]
        cua = FakeCua(states)
        ctrl = ClaudeAppController(
            cua, poll_sec=0.001, stable_polls=2, timeout_sec=2
        )
        reply = ctrl.ask("hello")
        self.assertEqual(reply, "Hello there, this is a test reply.")
        self.assertIn(("type_text", "hello"), cua.calls)
        self.assertIn(("press_key", "return"), cua.calls)

    def test_new_chat_clicks_button(self):
        cua = FakeCua(
            [
                state(
                    [
                        el(1, "button", "New chat", "", parent=0, h=30),
                        el(2, "textare", "Message", "", parent=0, h=80),
                    ]
                )
            ]
        )
        ctrl = ClaudeAppController(cua)
        note = ctrl.new_chat()
        self.assertIn("new chat", note.lower())
        self.assertEqual(cua.calls[0][0], "click")

    def test_stop_clicks_stop_button(self):
        cua = FakeCua(
            [
                state(
                    [
                        el(1, "button", "Stop", "", parent=0, h=30),
                        el(2, "textare", "Message", "", parent=0, h=80),
                    ]
                )
            ]
        )
        ctrl = ClaudeAppController(cua)
        note = ctrl.stop()
        self.assertIn("Stopped", note)
        self.assertEqual(cua.calls[0][0], "click")

    def test_ask_without_input_raises(self):
        cua = FakeCua(
            [
                state(
                    [
                        el(1, "button", "New chat", "", parent=0, h=30),
                    ]
                )
            ]
        )
        ctrl = ClaudeAppController(cua)
        with self.assertRaises(ControllerError):
            ctrl.ask("hello")

    def test_ask_times_out_without_reply(self):
        cua = FakeCua(
            [
                state(
                    [
                        el(1, "textare", "Message", "", parent=0, h=80),
                    ]
                )
                for _ in range(50)
            ]
        )
        ctrl = ClaudeAppController(cua, poll_sec=0.005, stable_polls=2, timeout_sec=0.3)
        with self.assertRaises(ControllerError):
            ctrl.ask("hello")

    def test_new_chat_falls_back_to_command_n(self):
        cua = FakeCua(
            [
                state(
                    [
                        el(1, "button", "Cancel", "", parent=0, h=30),
                        el(2, "textare", "Message", "", parent=0, h=80),
                    ]
                )
            ]
        )
        ctrl = ClaudeAppController(cua)
        note = ctrl.new_chat()
        self.assertIn("Command+N", note)
        self.assertIn(("press_key", "n"), cua.calls)

    def test_stop_falls_back_to_escape(self):
        cua = FakeCua(
            [
                state(
                    [
                        el(1, "button", "Cancel", "", parent=0, h=30),
                        el(2, "textare", "Message", "", parent=0, h=80),
                    ]
                )
            ]
        )
        ctrl = ClaudeAppController(cua)
        note = ctrl.stop()
        self.assertIn("Escape", note)
        self.assertIn(("press_key", "escape"), cua.calls)

    def test_ask_joins_reply_paragraphs(self):
        states = [
            state(
                [
                    el(1, "textare", "Message", "", parent=0, h=80),
                ]
            ),
            state(
                [
                    el(1, "textare", "Message", "hello", parent=0, h=80),
                    el(2, "text", "assistant", "First paragraph here.", parent=1, h=40),
                    el(3, "text", "assistant", "Second paragraph here.", parent=1, h=40),
                ],
                "s00000003",
            ),
            state(
                [
                    el(1, "textare", "Message", "hello", parent=0, h=80),
                    el(2, "text", "assistant", "First paragraph here.", parent=1, h=40),
                    el(3, "text", "assistant", "Second paragraph here.", parent=1, h=40),
                ],
                "s00000004",
            ),
        ]
        cua = FakeCua(states)
        ctrl = ClaudeAppController(cua, poll_sec=0.001, stable_polls=2, timeout_sec=2)
        reply = ctrl.ask("hello")
        self.assertIn("First paragraph here.", reply)
        self.assertIn("Second paragraph here.", reply)
        self.assertIn("\n", reply)


if __name__ == "__main__":
    unittest.main()
