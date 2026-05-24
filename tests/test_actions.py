import unittest

import _path  # noqa: F401

from twitchpulse.actions import (
    HoldAction,
    InvalidActionError,
    KeyAction,
    MouseClickAction,
    SequenceAction,
    WaitAction,
    parse_action,
    parse_action_list,
)


class ActionParsingTests(unittest.TestCase):
    def test_plain_key_string_becomes_key_action(self):
        action = parse_action("space")

        self.assertEqual(action, KeyAction(key="space"))

    def test_hold_action_accepts_explicit_duration(self):
        action = parse_action("hold:w:1.25")

        self.assertEqual(action, HoldAction(key="w", seconds=1.25))

    def test_mouse_action_accepts_left_and_right_buttons(self):
        self.assertEqual(parse_action("mouse:left"), MouseClickAction(button="left"))
        self.assertEqual(parse_action("mouse:right"), MouseClickAction(button="right"))

    def test_sequence_action_parses_nested_steps(self):
        action = parse_action(
            {
                "type": "sequence",
                "steps": [
                    "hold:w:0.2",
                    "mouse:left",
                    {"type": "wait", "seconds": 0.1},
                ],
            }
        )

        self.assertEqual(
            action,
            SequenceAction(
                steps=(
                    HoldAction(key="w", seconds=0.2),
                    MouseClickAction(button="left"),
                    WaitAction(seconds=0.1),
                )
            ),
        )

    def test_action_list_accepts_single_or_multiple_specs(self):
        self.assertEqual(parse_action_list("e"), (KeyAction(key="e"),))
        self.assertEqual(
            parse_action_list(["e", "hold:d:0.4"]),
            (KeyAction(key="e"), HoldAction(key="d", seconds=0.4)),
        )

    def test_multimedia_keys_are_rejected_by_default(self):
        with self.assertRaises(InvalidActionError):
            parse_action("volume_mute")

    def test_invalid_hold_duration_is_rejected(self):
        with self.assertRaises(InvalidActionError):
            parse_action("hold:w:not-a-number")


if __name__ == "__main__":
    unittest.main()

