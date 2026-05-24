import unittest

import _path  # noqa: F401

from twitchpulse.actions import HoldAction, KeyAction, MouseClickAction, SequenceAction, WaitAction
from twitchpulse.input_backend import (
    ActionRunner,
    RecordingInputBackend,
    virtual_key_for_key,
)


class InputBackendTests(unittest.TestCase):
    def test_wasd_keys_map_to_letter_virtual_keys_not_multimedia_keys(self):
        self.assertEqual(virtual_key_for_key("w"), 0x57)
        self.assertEqual(virtual_key_for_key("a"), 0x41)
        self.assertEqual(virtual_key_for_key("s"), 0x53)
        self.assertEqual(virtual_key_for_key("d"), 0x44)
        self.assertNotEqual(virtual_key_for_key("d"), 0xAD)  # VK_VOLUME_MUTE

    def test_action_runner_expands_sequence_without_touching_real_input(self):
        backend = RecordingInputBackend()
        runner = ActionRunner(backend)

        runner.execute(
            (
                SequenceAction(
                    steps=(
                        HoldAction(key="w", seconds=0.2),
                        WaitAction(seconds=0.1),
                        MouseClickAction(button="left"),
                    )
                ),
                KeyAction(key="space"),
            ),
            target={"hwnd": 123},
        )

        self.assertEqual(
            backend.events,
            [
                ("hold_key", "w", 0.2),
                ("wait", 0.1),
                ("click_mouse", "left"),
                ("press_key", "space"),
            ],
        )


if __name__ == "__main__":
    unittest.main()

