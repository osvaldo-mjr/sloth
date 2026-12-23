"""The pronunciations window's thread, with a fake in place of Tk: built once, asked again through its queue, ended by
quitting, and the file opened instead when there is no window. No window is ever shown."""

import logging
import sys
import threading

from sloth.pronunciation_window import PronunciationWindow, serve_window


class FakeServe:
    """Stands where Tk would: records what it is asked, and is built or not as the test says."""

    def __init__(self, builds=True, hold=None):
        self.builds = builds
        self.hold = hold  # an event the build waits for, to ask while it is still being built
        self.runs = 0
        self.requests = []
        self.ended = threading.Event()

    def __call__(self, make_screen, requests, ready):
        self.runs += 1
        try:
            if self.hold is not None:
                self.hold.wait(5)
            if not self.builds:
                return
            make_screen()
            ready()
            while True:
                request = requests.get(timeout=5)
                self.requests.append(request)
                if request == "quit":
                    return
        finally:
            self.ended.set()


def window_with(serve):
    opened = []
    return PronunciationWindow(lambda: "screen", lambda: opened.append("file"), serve, wait_seconds=5), opened


def test_the_window_is_built_once_and_asked_again_through_its_queue():
    serve = FakeServe()
    window, opened = window_with(serve)
    window.show()
    window.show()
    window.show()
    window.stop()
    assert serve.ended.is_set() and serve.runs == 1
    assert serve.requests == ["show", "show", "quit"] and opened == []


def test_a_window_that_cannot_be_built_opens_the_file_each_time_and_is_tried_once():
    serve = FakeServe(builds=False)
    window, opened = window_with(serve)
    window.show()
    window.show()
    assert opened == ["file", "file"] and serve.runs == 1
    window.stop()


def test_a_serve_that_raises_is_logged_and_the_file_opened(caplog):
    def broken(make_screen, requests, ready):
        raise RuntimeError("no display")

    window, opened = window_with(broken)
    with caplog.at_level(logging.ERROR):
        window.show()
    assert opened == ["file"] and "pronunciations window" in caplog.text


def test_asking_while_it_is_still_being_built_waits_for_it_and_opens_nothing():
    hold = threading.Event()
    serve = FakeServe(hold=hold)
    window, opened = window_with(serve)
    first = threading.Thread(target=window.show)
    first.start()
    window.show()  # the build is still waiting: this one is answered by the window that is coming
    hold.set()
    first.join(5)
    window.stop()
    assert opened == [] and serve.requests == ["quit"]


def test_stopping_a_window_never_asked_for_does_nothing():
    serve = FakeServe()
    window, _ = window_with(serve)
    window.stop()
    assert serve.runs == 0


def test_without_tkinter_the_window_is_not_made_and_this_is_logged_once(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "tkinter", None)  # what `import tkinter` meets on a Python without it
    readied = []
    with caplog.at_level(logging.ERROR):
        thread = threading.Thread(target=serve_window, args=(lambda: "screen", None, lambda: readied.append(1)))
        thread.start()  # its own thread: it makes the thread it runs on aware of the display's scale
        thread.join(5)
    assert readied == []
    assert [record.getMessage() for record in caplog.records] == [
        "the pronunciations window could not be made; the tray opens the file instead"]
