"""LastCopy against a fake sequence number and a fake clock: when another program last changed the clipboard, and that
Sloth's own writes are never taken for one."""

import time

from sloth.last_copy import LastCopy


class Rig:
    def __init__(self) -> None:
        self.sequence = 100
        self.now = 1000.0
        self.last = LastCopy(lambda: self.sequence, clock=lambda: self.now)

    def copy(self) -> None:
        """Another program changes the clipboard."""
        self.sequence += 1

    def later(self, seconds: float) -> None:
        self.now += seconds


def test_a_clipboard_nobody_changed_since_the_start_has_no_age():
    rig = Rig()
    rig.last.look()
    rig.later(5)
    rig.last.look()
    assert rig.last.age() is None  # what was copied before Sloth started is not a copy it saw


def test_a_change_is_as_old_as_the_look_that_found_it():
    rig = Rig()
    rig.last.look()
    rig.copy()
    rig.last.look()
    rig.later(7)
    assert rig.last.age() == 7


def test_a_later_change_replaces_the_earlier_one():
    rig = Rig()
    rig.last.look()
    rig.copy()
    rig.last.look()
    rig.later(20)
    rig.copy()
    rig.last.look()
    rig.later(2)
    assert rig.last.age() == 2


def test_a_look_that_finds_nothing_new_leaves_the_age_running():
    rig = Rig()
    rig.last.look()
    rig.copy()
    rig.last.look()
    rig.later(3)
    rig.last.look()
    rig.later(3)
    assert rig.last.age() == 6


def test_a_write_of_our_own_is_not_a_copy():
    rig = Rig()
    rig.last.look()
    rig.copy()  # Sloth puts the clipboard back
    rig.last.mine(rig.sequence)
    rig.last.look()
    assert rig.last.age() is None


def test_a_write_of_our_own_seen_before_it_was_named_is_forgotten():
    rig = Rig()
    rig.last.look()
    rig.copy()
    rig.last.look()  # the watch looked between the write and the call that names it
    rig.last.mine(rig.sequence)
    assert rig.last.age() is None


def test_a_copy_made_after_a_write_of_our_own_counts():
    rig = Rig()
    rig.last.look()
    rig.copy()
    rig.last.mine(rig.sequence)
    rig.later(4)
    rig.copy()
    rig.last.look()
    rig.later(1)
    assert rig.last.age() == 1


def test_the_watch_looks_until_it_is_stopped():
    looked = []
    last = LastCopy(lambda: looked.append(1) or 100, clock=lambda: 0.0, interval=0.01)
    last.start()
    try:
        for _ in range(200):  # up to 2 s for three looks 10 ms apart
            if len(looked) >= 3:
                break
            time.sleep(0.01)
    finally:
        last.stop()
    assert len(looked) >= 3
    seen = len(looked)
    time.sleep(0.05)
    assert len(looked) == seen  # stopped: nothing looks any more
