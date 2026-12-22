"""capture_selection against a fake clipboard: what is read aloud, and that what the person had copied is put back."""

from sloth.capture import Captured, capture_selection
from sloth.win.clipboard import ClipboardBusy

CF_TEXT = 1
CF_DIB = 8
CF_UNICODETEXT = 13
HTML = 0xC0A1  # stands for the registered "HTML Format"


class FakeClipboard:
    """Holds formats and a sequence number like the real one, counts restores, and raises ClipboardBusy when told to."""

    def __init__(self, formats: list[tuple[int, bytes]]) -> None:
        self.formats = list(formats)
        self.sequence = 100
        self.restored: list[list[tuple[int, bytes]]] = []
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
        self._maybe_busy("read_html")
        for fmt, data in self.formats:
            if fmt == HTML:
                return data.split(b"\0", 1)[0]
        return None

    def read_text(self) -> str | None:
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


BEFORE = [(CF_UNICODETEXT, "o que eu tinha copiado\0".encode("utf-16-le")), (CF_TEXT, b"o que eu tinha copiado\0")]


def test_selection_with_html_and_text_is_returned_and_clipboard_put_back():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    result = capture_selection(clipboard, lambda: clipboard.copy("<p>Olá</p>", "Olá"), sleep=clock.sleep)
    assert result == Captured(html=b"<p>Ol\xc3\xa1</p>", text="Olá")
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE


def test_nothing_selected_returns_none_and_never_restores():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    sent = []
    assert capture_selection(clipboard, lambda: sent.append("copy"), wait=0.5, sleep=clock.sleep) is None
    assert sent == ["copy"]
    assert clipboard.restored == []
    assert clipboard.formats == BEFORE
    assert abs(clock.now - 0.5) < 1e-6  # it waited the whole wait, in 10 ms steps, and no longer
    assert all(abs(s - 0.01) < 1e-9 for s in clock.slept)


def test_whitespace_only_copy_returns_none_and_restores():
    clipboard = FakeClipboard(BEFORE)
    result = capture_selection(clipboard, lambda: clipboard.copy(None, " \r\n\t "), sleep=FakeTime().sleep)
    assert result is None
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE


def test_text_without_html_is_returned_with_html_none():
    clipboard = FakeClipboard(BEFORE)
    result = capture_selection(clipboard, lambda: clipboard.copy(None, "ls -la"), sleep=FakeTime().sleep)
    assert result == Captured(html=None, text="ls -la")
    assert clipboard.formats == BEFORE


def test_image_on_the_clipboard_survives():
    image = [(CF_DIB, b"dib-bytes")]
    clipboard = FakeClipboard(image)
    result = capture_selection(clipboard, lambda: clipboard.copy(None, "legenda"), sleep=FakeTime().sleep)
    assert result == Captured(html=None, text="legenda")
    assert clipboard.restored == [image]
    assert clipboard.formats == image


def test_empty_clipboard_is_left_empty():
    clipboard = FakeClipboard([])
    capture_selection(clipboard, lambda: clipboard.copy(None, "texto"), sleep=FakeTime().sleep)
    assert clipboard.restored == [[]]
    assert clipboard.formats == []


def test_busy_clipboard_returns_none():
    # Before the copy: nothing is sent, nothing is restored.
    clipboard = FakeClipboard(BEFORE)
    clipboard.busy = {"snapshot"}
    sent = []
    assert capture_selection(clipboard, lambda: sent.append("copy"), sleep=FakeTime().sleep) is None
    assert sent == []
    assert clipboard.restored == []

    # After it: the selection is not read, and what was there before is still put back.
    clipboard = FakeClipboard(BEFORE)
    clipboard.busy = {"read_html"}
    assert capture_selection(clipboard, lambda: clipboard.copy("<p>x</p>", "x"), sleep=FakeTime().sleep) is None
    assert clipboard.restored == [BEFORE]
    assert clipboard.formats == BEFORE

    clipboard = FakeClipboard(BEFORE)
    clipboard.busy = {"read_text"}
    assert capture_selection(clipboard, lambda: clipboard.copy(None, "x"), sleep=FakeTime().sleep) is None
    assert clipboard.formats == BEFORE


def test_restore_that_finds_the_clipboard_busy_tries_again():
    clipboard = FakeClipboard(BEFORE)
    clipboard.busy, clipboard.busy_times = {"restore"}, 2
    result = capture_selection(clipboard, lambda: clipboard.copy(None, "Olá"), sleep=FakeTime().sleep)
    assert result == Captured(html=None, text="Olá")
    assert len(clipboard.restored) == 3
    assert clipboard.formats == BEFORE


def test_restore_that_never_gets_the_clipboard_still_returns_what_was_captured():
    clipboard = FakeClipboard(BEFORE)
    clipboard.busy = {"restore"}
    result = capture_selection(clipboard, lambda: clipboard.copy(None, "Olá"), sleep=FakeTime().sleep)
    assert result == Captured(html=None, text="Olá")
    assert len(clipboard.restored) == 4  # the first attempt and three more, each waiting up to 250 ms


def test_copy_that_arrives_late_within_the_wait_is_seen():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    send = lambda: clock.at.append((0.3, lambda: clipboard.copy("<b>tarde</b>", "tarde")))
    assert capture_selection(clipboard, send, wait=0.5, sleep=clock.sleep) == Captured(html=b"<b>tarde</b>", text="tarde")
    assert abs(clock.now - 0.3) < 1e-6  # it stopped waiting as soon as the copy arrived
    assert clipboard.formats == BEFORE


def test_copy_that_arrives_after_the_wait_is_not_read_and_not_restored():
    clipboard = FakeClipboard(BEFORE)
    clock = FakeTime()
    send = lambda: clock.at.append((0.6, lambda: clipboard.copy(None, "tarde demais")))
    assert capture_selection(clipboard, send, wait=0.5, sleep=clock.sleep) is None
    assert clipboard.restored == []


def test_send_copy_that_fails_returns_none_and_touches_nothing():
    clipboard = FakeClipboard(BEFORE)

    def refused() -> None:
        raise OSError(5, "SendInput refused")

    assert capture_selection(clipboard, refused, sleep=FakeTime().sleep) is None
    assert clipboard.restored == []
    assert clipboard.formats == BEFORE
