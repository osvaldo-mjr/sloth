"""What a capture reads aloud and what it gives back: capture_selection against a fake clipboard, and the decisions of the
clipboard module that settle what survives (which formats are kept, what happens when Windows refuses one), with Win32 faked."""

import logging

import pytest

from sloth import capture as capture_module
from sloth.capture import Captured, capture_selection
from sloth.win import clipboard as real_clipboard
from sloth.win.clipboard import ClipboardBusy, ClipboardRefused

CF_TEXT = 1
CF_DIB = 8
CF_UNICODETEXT = 13
HTML = 0xC0A1  # stands for the registered "HTML Format"


class FakeClipboard:
    """Holds formats and a sequence number like the real one, counts restores and reads, and raises ClipboardBusy when told to."""

    def __init__(self, formats: list[tuple[int, bytes]]) -> None:
        self.formats = list(formats)
        self.sequence = 100
        self.restored: list[list[tuple[int, bytes]]] = []
        self.reads: list[str] = []
        self.busy: set[str] = set()  # names of the functions that raise ClipboardBusy
        self.busy_times = 0  # how many calls in `busy` raise before they start working; 0 means always

    def _maybe_busy(self, name: str) -> None:
        if name in self.busy:
            if self.busy_times == 0:
                raise ClipboardBusy("busy")
            self.busy_times -= 1
            if self.busy_times == 0:
                self.busy.discard(name)
            raise ClipboardBusy("busy")

    def copy(self, html: str | None, text: str) -> None:
        """What the foreground window does when it receives Ctrl+C."""
        self.formats = [(CF_UNICODETEXT, (text + "\0").encode("utf-16-le"))]
        if html is not None:
            self.formats.insert(0, (HTML, html.encode("utf-8") + b"\0"))
        self.sequence += 1

    def sequence_number(self) -> int:
        return self.sequence

    def snapshot(self) -> list[tuple[int, bytes]]:
        self._maybe_busy("snapshot")
        return list(self.formats)

    def restore(self, saved: list[tuple[int, bytes]]) -> None:
        self.restored.append(list(saved))
        self._maybe_busy("restore")
        self.formats = list(saved)
        self.sequence += 1

    def read_html(self) -> bytes | None:
        self.reads.append("html")
        self._maybe_busy("read_html")
        for fmt, data in self.formats:
            if fmt == HTML:
                return data.split(b"\0", 1)[0]
        return None

    def read_text(self) -> str | None:
        self.reads.append("text")
        self._maybe_busy("read_text")
        for fmt, data in self.formats:
            if fmt == CF_UNICODETEXT:
                return data.decode("utf-16-le").split("\0", 1)[0]
        return None


class FakeTime:
    """sleep() that only advances a counter, and things scheduled to happen at a moment of it."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []
        self.at: list[tuple[float, object]] = []

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds
        due = [(t, f) for t, f in self.at if t <= self.now + 1e-9]
        self.at = [(t, f) for t, f in self.at if t > self.now + 1e-9]
        for _, action in due:
            action()


def run_now(work) -> None:
    """A spawn that runs the late-copy watch on the test's own thread, to the end, before capture_selection returns."""
    work()


def capture(clipboard, send, clock=None, **options):
    """capture_selection with the watch run at once, on its own clock unless the test shares one."""
    clock = clock or FakeTime()
    options.setdefault("spawn", run_now)
    options.setdefault("watch_sleep", FakeTime().sleep)
    return capture_selection(clipboard, send, sleep=clock.sleep, **options)


BEFORE = [(CF_UNICODETEXT, "o que eu tinha copiado\0".encode("utf-16-le")), (CF_TEXT, b"o que eu tinha copiado\0")]


@pytest.fixture(autouse=True)
def no_watch_left_from_another_test():
    capture_module._LateCopy._pending = None
    yield
    capture_module._LateCopy._pending = None


def test_selection_with_html_and_text_is_returned_and_clipboard_put_back():
    clipboard = FakeClipboard(BEFORE)
    result = capture(clipboard, lambda: clipboard.copy("<p>Olá</p>", "Olá"))
    assert result == Captured(html=b"<p>Ol\xc3\xa1</p>", text="Olá")
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE


def test_nothing_selected_returns_none_and_never_restores():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    sent = []
    assert capture(clipboard, lambda: sent.append("copy"), clock, wait=0.5) is None
    assert sent == ["copy"]
    assert clipboard.restored == []
    assert clipboard.formats == BEFORE
    assert abs(clock.now - 0.5) < 1e-6  # it waited the whole wait, in 10 ms steps, and no longer
    assert all(abs(s - 0.01) < 1e-9 for s in clock.slept)


def test_whitespace_only_copy_returns_none_and_restores():
    clipboard = FakeClipboard(BEFORE)
    assert capture(clipboard, lambda: clipboard.copy(None, " \r\n\t ")) is None
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE


def test_text_without_html_is_returned_with_html_none():
    clipboard = FakeClipboard(BEFORE)
    assert capture(clipboard, lambda: clipboard.copy(None, "ls -la")) == Captured(html=None, text="ls -la")
    assert clipboard.formats == BEFORE


def test_image_on_the_clipboard_survives():
    image = [(CF_DIB, b"dib-bytes")]
    clipboard = FakeClipboard(image)
    assert capture(clipboard, lambda: clipboard.copy(None, "legenda")) == Captured(html=None, text="legenda")
    assert clipboard.restored == [image]
    assert clipboard.formats == image


def test_empty_clipboard_is_left_empty():
    clipboard = FakeClipboard([])
    capture(clipboard, lambda: clipboard.copy(None, "texto"))
    assert clipboard.restored == [[]]
    assert clipboard.formats == []


def test_busy_clipboard_returns_none():
    # Before the copy: nothing is sent, nothing is restored.
    clipboard = FakeClipboard(BEFORE)
    clipboard.busy = {"snapshot"}
    sent = []
    assert capture(clipboard, lambda: sent.append("copy")) is None
    assert sent == []
    assert clipboard.restored == []

    # After it: the selection is not read, and what was there before is still put back.
    clipboard = FakeClipboard(BEFORE)
    clipboard.busy = {"read_html"}
    assert capture(clipboard, lambda: clipboard.copy("<p>x</p>", "x")) is None
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE

    clipboard = FakeClipboard(BEFORE)
    clipboard.busy = {"read_text"}
    assert capture(clipboard, lambda: clipboard.copy(None, "x")) is None
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE


def test_restore_that_finds_the_clipboard_busy_tries_again():
    clipboard = FakeClipboard(BEFORE)
    clipboard.busy, clipboard.busy_times = {"restore"}, 2
    assert capture(clipboard, lambda: clipboard.copy(None, "Olá")) == Captured(html=None, text="Olá")
    assert len(clipboard.restored) == 3
    assert clipboard.formats == BEFORE


def test_restore_that_never_gets_the_clipboard_still_returns_what_was_captured(caplog):
    clipboard = FakeClipboard(BEFORE)
    clipboard.busy = {"restore"}
    with caplog.at_level(logging.WARNING, logger="sloth.capture"):
        assert capture(clipboard, lambda: clipboard.copy(None, "Olá")) == Captured(html=None, text="Olá")
    assert len(clipboard.restored) == 4  # the first attempt and three more, each waiting up to 250 ms
    assert "could not be put back" in caplog.text


def test_copy_that_arrives_late_within_the_wait_is_seen():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    send = lambda: clock.at.append((0.3, lambda: clipboard.copy("<b>tarde</b>", "tarde")))
    assert capture(clipboard, send, clock, wait=0.5) == Captured(html=b"<b>tarde</b>", text="tarde")
    assert abs(clock.now - 0.3) < 1e-6  # it stopped waiting as soon as the copy arrived
    assert clipboard.formats == BEFORE


class FakeLastCopy:
    """Says how long ago another program changed the clipboard, and records what it is told and when it is asked."""

    def __init__(self, age: float | None) -> None:
        self._age = age
        self.asked: list[str] = []
        self.ours: list[int] = []

    def look(self) -> None:
        self.asked.append("look")

    def age(self) -> float | None:
        self.asked.append("age")
        return self._age

    def mine(self, sequence: int) -> None:
        self.ours.append(sequence)


COPIED = [(CF_UNICODETEXT, "do terminal\0".encode("utf-16-le"))]


def test_a_press_that_copies_nothing_reads_what_another_program_copied_a_moment_before():
    # Claude Code's full-screen interface copies the selection itself when the mouse is let go, and answers nothing
    # to the copy chord: on 2026-12-23 the selection was on the clipboard and the press read nothing.
    clipboard = FakeClipboard(COPIED)
    clock = FakeTime()
    last_copy = FakeLastCopy(age=4.0)
    assert capture(clipboard, lambda: None, clock, wait=0.5, last_copy=last_copy) == Captured(html=None, text="do terminal")
    assert clipboard.restored == [] and clipboard.formats == COPIED  # the clipboard is theirs: nothing is put back
    assert abs(clock.now - 0.5) < 1e-6  # the window was still given its whole wait to copy
    assert last_copy.asked[:2] == ["look", "age"]  # asked at the press, after a look of its own


def test_a_copy_made_too_long_before_the_press_is_not_read():
    clipboard = FakeClipboard(COPIED)
    assert capture(clipboard, lambda: None, wait=0.5, last_copy=FakeLastCopy(age=31.0)) is None
    assert clipboard.reads == []


def test_a_clipboard_nobody_was_seen_changing_is_not_read():
    clipboard = FakeClipboard(COPIED)
    assert capture(clipboard, lambda: None, wait=0.5, last_copy=FakeLastCopy(age=None)) is None
    assert clipboard.reads == []


def test_a_window_that_copies_is_read_and_not_the_copy_made_before_it():
    clipboard = FakeClipboard(COPIED)
    last_copy = FakeLastCopy(age=2.0)
    result = capture(clipboard, lambda: clipboard.copy(None, "a seleção"), wait=0.5, last_copy=last_copy)
    assert result == Captured(html=None, text="a seleção")
    assert clipboard.formats == COPIED


def test_putting_the_clipboard_back_is_named_as_a_write_of_our_own():
    clipboard = FakeClipboard(BEFORE)
    last_copy = FakeLastCopy(age=None)
    capture(clipboard, lambda: clipboard.copy(None, "a seleção"), wait=0.5, last_copy=last_copy)
    assert last_copy.ours == [clipboard.sequence]  # the number the clipboard was left with, the window's copy before it


def test_a_late_copy_put_back_is_named_as_a_write_of_our_own():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    last_copy = FakeLastCopy(age=None)
    send = lambda: clock.at.append((0.8, lambda: clipboard.copy(None, "lento")))
    capture(clipboard, send, clock, wait=0.5, grace=1.0, watch_sleep=clock.sleep, last_copy=last_copy)
    assert clipboard.formats == BEFORE and last_copy.ours == [clipboard.sequence]


def test_reading_an_earlier_copy_is_logged_without_what_was_copied(caplog):
    clipboard = FakeClipboard([(CF_UNICODETEXT, "segredo\0".encode("utf-16-le"))])
    with caplog.at_level(logging.INFO, logger="sloth.capture"):
        capture(clipboard, lambda: None, wait=0.5, last_copy=FakeLastCopy(age=4.4))
    assert "copied 4 s before the press is read" in caplog.text and "segredo" not in caplog.text


def test_a_press_waits_half_a_second_for_the_copy_unless_told_otherwise():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    assert capture(clipboard, lambda: None, clock) is None
    assert abs(clock.now - 0.5) < 1e-6


def test_how_long_the_copy_took_is_logged_without_what_was_copied(caplog):
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    send = lambda: clock.at.append((0.3, lambda: clipboard.copy(None, "segredo")))
    with caplog.at_level(logging.INFO, logger="sloth.capture"):
        capture(clipboard, send, clock, wait=0.5)
    assert "the copy landed after 300 ms" in caplog.text and "segredo" not in caplog.text


def test_a_wait_that_ends_with_no_copy_is_logged(caplog):
    clipboard = FakeClipboard(BEFORE)
    with caplog.at_level(logging.INFO, logger="sloth.capture"):
        capture(clipboard, lambda: None, wait=0.5)
    assert "no copy landed within 500 ms" in caplog.text


def test_a_copy_put_back_after_the_wait_is_logged_without_what_was_copied(caplog):
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    send = lambda: clock.at.append((0.8, lambda: clipboard.copy(None, "segredo")))
    with caplog.at_level(logging.INFO, logger="sloth.capture"):
        capture(clipboard, send, clock, wait=0.5, grace=1.0, watch_sleep=clock.sleep)
    assert "a copy landed after the wait and was put back unread" in caplog.text and "segredo" not in caplog.text


def test_copy_that_lands_after_the_wait_is_put_back_and_not_read():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    send = lambda: clock.at.append((0.8, lambda: clipboard.copy("<p>lento</p>", "lento")))
    assert capture(clipboard, send, clock, wait=0.5, grace=1.0, watch_sleep=clock.sleep) is None
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE
    assert clipboard.reads == []
    assert abs(clock.now - 0.8) < 1e-6  # the watch stopped as soon as it put the clipboard back
    assert all(abs(s - 0.05) < 1e-9 for s in clock.slept[50:])  # after the wait, the watch looks every 50 ms


def test_watch_that_sees_nothing_leaves_the_clipboard_untouched():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    assert capture(clipboard, lambda: None, clock, wait=0.5, grace=1.0, watch_sleep=clock.sleep) is None
    assert clipboard.restored == []
    assert clipboard.reads == []
    assert abs(clock.now - 1.5) < 1e-6


def test_copy_that_lands_after_the_grace_is_not_touched():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    send = lambda: clock.at.append((1.6, lambda: clipboard.copy(None, "tarde demais")))
    assert capture(clipboard, send, clock, wait=0.5, grace=1.0, watch_sleep=clock.sleep) is None
    assert clipboard.restored == []


def test_watch_runs_through_spawn_and_with_its_own_sleep():
    clipboard = FakeClipboard(BEFORE)
    pending = []
    watch_clock = FakeTime()
    assert capture(clipboard, lambda: None, spawn=pending.append, watch_sleep=watch_clock.sleep) is None
    assert len(pending) == 1 and watch_clock.now == 0.0  # handed off, not run on the caller's thread
    clipboard.copy(None, "lento")
    pending[0]()
    assert clipboard.restored == [BEFORE]
    assert abs(watch_clock.now - 0.05) < 1e-6


def test_a_new_capture_cancels_the_watch_of_the_last_one():
    # Otherwise the old watch would see the new capture's own copy and put the clipboard back under it.
    clipboard = FakeClipboard(BEFORE)
    pending = []
    assert capture(clipboard, lambda: None, spawn=pending.append) is None
    assert capture(clipboard, lambda: clipboard.copy(None, "segunda"), spawn=pending.append) == Captured(None, "segunda")
    assert clipboard.restored == [BEFORE]
    pending[0]()  # the first watch runs late: the sequence number has moved, but it was cancelled
    assert clipboard.restored == [BEFORE]


def test_a_late_copy_that_landed_between_two_polls_is_put_back_before_the_next_capture():
    clipboard = FakeClipboard(BEFORE)
    pending = []
    assert capture(clipboard, lambda: None, spawn=pending.append) is None
    clipboard.copy(None, "primeira")  # press 1's slow copy lands; its watch has not looked yet
    result = capture(clipboard, lambda: clipboard.copy(None, "segunda"), spawn=pending.append)
    assert result == Captured(None, "segunda")
    assert clipboard.restored == [BEFORE, BEFORE]  # the watch's snapshot first, then press 2's, which is the same
    assert clipboard.formats == BEFORE
    assert len(pending) == 1  # nothing is still in flight, so press 2 arms nothing
    pending[0]()
    assert clipboard.restored == [BEFORE, BEFORE]


def test_a_capture_that_finds_the_clipboard_busy_hands_the_pending_watch_on():
    clipboard = FakeClipboard(BEFORE)
    pending = []
    assert capture(clipboard, lambda: None, spawn=pending.append) is None
    clipboard.busy = {"snapshot"}
    sent = []
    assert capture(clipboard, lambda: sent.append("copy"), spawn=pending.append) is None
    assert sent == []
    assert len(pending) == 2  # the first watch was not given up: a new one carries its snapshot on
    clipboard.copy(None, "primeira")  # press 1's slow copy lands only now
    pending[0]()  # the cancelled one does nothing
    assert clipboard.restored == []
    pending[1]()
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE


def test_a_capture_that_read_while_a_copy_was_in_flight_watches_for_its_own_late_copy():
    clipboard = FakeClipboard(BEFORE)
    pending = []
    assert capture(clipboard, lambda: None, spawn=pending.append) is None
    clock = FakeTime()
    send = lambda: clock.at.append((0.1, lambda: clipboard.copy(None, "primeira")))  # press 1's copy, in press 2's wait
    assert capture(clipboard, send, clock, spawn=pending.append) == Captured(None, "primeira")
    assert clipboard.restored == [BEFORE]
    assert len(pending) == 2
    clipboard.copy(None, "segunda")  # and then press 2's own slow copy
    pending[1]()
    assert clipboard.restored == [BEFORE, BEFORE]
    assert clipboard.formats == BEFORE
    assert clipboard.reads == ["html", "text"]  # only press 2 read; no watch ever does


def test_two_copies_in_flight_are_both_put_back():
    clipboard = FakeClipboard(BEFORE)
    pending = []
    watch_clock = FakeTime()
    assert capture(clipboard, lambda: None, spawn=pending.append) is None
    assert capture(clipboard, lambda: None, spawn=pending.append, watch_sleep=watch_clock.sleep) is None
    assert len(pending) == 2
    watch_clock.at += [(0.1, lambda: clipboard.copy(None, "primeira")), (0.3, lambda: clipboard.copy(None, "segunda"))]
    pending[1]()
    assert clipboard.restored == [BEFORE, BEFORE]
    assert clipboard.formats == BEFORE
    assert clipboard.reads == []


def test_an_ordinary_capture_arms_no_watch():
    # A watch after every reading would undo the person's next copy of their own for a second.
    clipboard = FakeClipboard(BEFORE)
    spawned = []
    assert capture(clipboard, lambda: clipboard.copy(None, "Olá"), spawn=spawned.append) == Captured(None, "Olá")
    assert spawned == []
    assert capture_module._LateCopy._pending is None


def test_a_watch_that_cannot_be_started_is_logged_and_forgotten(caplog):
    clipboard = FakeClipboard(BEFORE)

    def broken(work) -> None:
        raise RuntimeError("can't start new thread")

    with caplog.at_level(logging.WARNING, logger="sloth.capture"):
        assert capture(clipboard, lambda: None, spawn=broken) is None
    assert "could not be started" in caplog.text
    assert capture_module._LateCopy._pending is None


def test_a_copy_that_was_not_sent_returns_none_and_arms_nothing():
    # send_copy says False when the shortcut was still held: nothing reached the window, so nothing can land.
    clipboard = FakeClipboard(BEFORE)
    clock, spawned = FakeTime(), []
    assert capture(clipboard, lambda: False, clock, spawn=spawned.append) is None
    assert clipboard.restored == [] and clipboard.reads == [] and clipboard.formats == BEFORE
    assert spawned == [] and capture_module._LateCopy._pending is None
    assert clock.now == 0.0  # and it does not wait for a copy it knows is not coming


def test_a_copy_not_sent_still_hands_on_an_earlier_press_watch():
    clipboard = FakeClipboard(BEFORE)
    pending = []
    assert capture(clipboard, lambda: None, spawn=pending.append) is None  # press 1: its copy is still in flight
    assert capture(clipboard, lambda: False, spawn=pending.append) is None  # press 2: held too long, sent nothing
    assert len(pending) == 2
    clipboard.copy(None, "primeira")  # press 1's slow copy lands only now
    pending[0]()
    pending[1]()
    assert clipboard.restored == [BEFORE] and clipboard.formats == BEFORE


def test_send_copy_that_fails_returns_none_and_touches_nothing():
    clipboard = FakeClipboard(BEFORE)

    def refused() -> None:
        raise OSError(5, "SendInput refused")

    assert capture(clipboard, refused) is None
    assert clipboard.restored == []
    assert clipboard.formats == BEFORE


# The clipboard module itself, where it decides what survives.

@pytest.mark.parametrize("fmt", [2, 3, 9, 14, 0x80, 0x81, 0x82, 0x83, 0x8E, 0x200, 0x2FF, 0x300, 0x3FF])
def test_handle_formats_are_not_kept(fmt):
    assert not real_clipboard._is_plain_memory(fmt)


@pytest.mark.parametrize("fmt", [1, 7, 8, 13, 15, 16, 17, 0xC000, 0xC2F0, 0xFFFF])
def test_memory_formats_are_kept(fmt):
    assert real_clipboard._is_plain_memory(fmt)


class FakeUser32:
    """The clipboard calls restore makes, with SetClipboardData refusing the formats it is told to refuse."""

    def __init__(self, refuse: set[int]) -> None:
        self.refuse = refuse
        self.accepted: list[int] = []

    def OpenClipboard(self, owner):
        return 1

    def CloseClipboard(self):
        return 1

    def EmptyClipboard(self):
        self.accepted = []
        return 1

    def RegisterClipboardFormatW(self, name):
        return 0xC2F0

    def SetClipboardData(self, fmt, handle):
        if fmt in self.refuse:
            return None
        self.accepted.append(fmt)
        real_clipboard._kernel32.GlobalFree(handle)  # the fake keeps nothing, so it gives the memory back
        return handle


def test_a_refused_format_is_logged_and_the_others_still_go(monkeypatch, caplog):
    user32 = FakeUser32(refuse={CF_TEXT})
    monkeypatch.setattr(real_clipboard, "_user32", user32)
    with caplog.at_level(logging.WARNING, logger="sloth.win.clipboard"):
        real_clipboard.restore(BEFORE)
    assert user32.accepted == [CF_UNICODETEXT, 0xC2F0]
    assert "0x0001" in caplog.text


def test_restore_that_puts_nothing_back_raises(monkeypatch, caplog):
    monkeypatch.setattr(real_clipboard, "_user32", FakeUser32(refuse={CF_TEXT, CF_UNICODETEXT}))
    with caplog.at_level(logging.WARNING, logger="sloth.win.clipboard"), pytest.raises(ClipboardRefused):
        real_clipboard.restore(BEFORE)
    assert "0x000d" in caplog.text and "0x0001" in caplog.text
    assert issubclass(ClipboardRefused, ClipboardBusy)  # so capture tries again, and then says it could not


def test_restore_of_nothing_needs_no_format_accepted(monkeypatch):
    user32 = FakeUser32(refuse=set())
    monkeypatch.setattr(real_clipboard, "_user32", user32)
    real_clipboard.restore([])
    assert user32.accepted == []
