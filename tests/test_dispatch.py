import unittest

import _path  # noqa: F401

from twitchpulse.actions import KeyAction
from twitchpulse.config import load_config_from_dict
from twitchpulse.dispatch import Dispatcher, RedemptionEvent


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now


class FakeTargets:
    def __init__(self, target=None):
        self.target = target
        self.focused = []

    def resolve(self, profile):
        return self.target

    def focus(self, target):
        self.focused.append(target)
        return True


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, actions, target):
        self.calls.append((tuple(actions), target))


def build_config(allow_fallback=False):
    return load_config_from_dict(
        {
            "version": 1,
            "twitch": {
                "channel_login": "streamer",
                "client_id": "client-1",
            },
            "targeting": {
                "allow_active_window_fallback": allow_fallback,
            },
            "profiles": [
                {
                    "name": "Roblox",
                    "processes": ["RobloxPlayerBeta.exe"],
                    "title_patterns": ["Roblox"],
                    "rewards": {
                        "Jump": "space",
                    },
                    "rate_limit_seconds": 1.0,
                    "focus_before_input": True,
                }
            ],
        }
    )


class DispatchTests(unittest.TestCase):
    def test_missing_target_skips_action_by_default(self):
        executor = FakeExecutor()
        dispatcher = Dispatcher(
            config=build_config(),
            targets=FakeTargets(target=None),
            executor=executor,
            clock=FakeClock(),
        )

        result = dispatcher.handle_redemption(
            RedemptionEvent(message_id="m1", reward_title="Jump", user_name="viewer")
        )

        self.assertFalse(result.executed)
        self.assertEqual(result.reason, "target_not_found")
        self.assertEqual(executor.calls, [])

    def test_explicit_active_window_fallback_allows_missing_target(self):
        executor = FakeExecutor()
        dispatcher = Dispatcher(
            config=build_config(allow_fallback=True),
            targets=FakeTargets(target=None),
            executor=executor,
            clock=FakeClock(),
        )

        result = dispatcher.handle_redemption(
            RedemptionEvent(message_id="m1", reward_title="Jump", user_name="viewer")
        )

        self.assertTrue(result.executed)
        self.assertEqual(executor.calls, [((KeyAction(key="space"),), None)])

    def test_known_target_is_focused_before_input(self):
        executor = FakeExecutor()
        targets = FakeTargets(target={"hwnd": 123})
        dispatcher = Dispatcher(
            config=build_config(),
            targets=targets,
            executor=executor,
            clock=FakeClock(),
        )

        result = dispatcher.handle_redemption(
            RedemptionEvent(message_id="m1", reward_title="Jump", user_name="viewer")
        )

        self.assertTrue(result.executed)
        self.assertEqual(targets.focused, [{"hwnd": 123}])
        self.assertEqual(executor.calls, [((KeyAction(key="space"),), {"hwnd": 123})])

    def test_duplicate_message_id_is_ignored(self):
        executor = FakeExecutor()
        dispatcher = Dispatcher(
            config=build_config(allow_fallback=True),
            targets=FakeTargets(target=None),
            executor=executor,
            clock=FakeClock(),
        )

        dispatcher.handle_redemption(
            RedemptionEvent(message_id="m1", reward_title="Jump", user_name="viewer")
        )
        result = dispatcher.handle_redemption(
            RedemptionEvent(message_id="m1", reward_title="Jump", user_name="viewer")
        )

        self.assertFalse(result.executed)
        self.assertEqual(result.reason, "duplicate_event")
        self.assertEqual(len(executor.calls), 1)

    def test_rate_limit_is_per_profile_and_reward(self):
        clock = FakeClock()
        executor = FakeExecutor()
        dispatcher = Dispatcher(
            config=build_config(allow_fallback=True),
            targets=FakeTargets(target=None),
            executor=executor,
            clock=clock,
        )

        dispatcher.handle_redemption(
            RedemptionEvent(message_id="m1", reward_title="Jump", user_name="viewer")
        )
        clock.now += 0.2
        result = dispatcher.handle_redemption(
            RedemptionEvent(message_id="m2", reward_title="Jump", user_name="viewer")
        )

        self.assertFalse(result.executed)
        self.assertEqual(result.reason, "rate_limited")
        self.assertEqual(len(executor.calls), 1)


if __name__ == "__main__":
    unittest.main()

