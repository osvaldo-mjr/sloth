"""Listeners that stand where `sloth.win.keys.HotkeyListener` would, for the tests of the running shortcuts and of the
shortcuts window: each records whether it listens, and a combination the test lists is refused as another program's
(or fails some other way). No real shortcut is ever registered."""

from sloth.win.keys import HotkeyTaken


class FakeListener:
    def __init__(self, combo, on_press, refusal=None):
        self.combo, self.on_press, self.refusal = combo, on_press, refusal
        self.started = self.stopped = False

    def start(self):
        if self.refusal:
            raise self.refusal
        self.started = True

    def stop(self):
        self.stopped = True


class FakeListeners:
    """Makes the listeners `Shortcuts` asks for; a combination in `taken` is refused as another program's, one in
    `broken` fails some other way."""

    def __init__(self, taken=(), broken=()):
        self.taken, self.broken = set(taken), set(broken)
        self.made = []

    def __call__(self, combo, on_press):
        refusal = HotkeyTaken(1409, "taken") if combo in self.taken else \
            TimeoutError("no answer") if combo in self.broken else None
        listener = FakeListener(combo, on_press, refusal)
        self.made.append(listener)
        return listener

    def listening(self):
        """Each combination that is on now, with the name of its press."""
        return sorted((l.combo, l.on_press.__name__) for l in self.made if l.started and not l.stopped)
