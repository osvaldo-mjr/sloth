"""The one thread Tk lives on, with a fake in place of Tk: started once for every window, each window built the first
time it is asked for and asked again through the queue (with what to open it on), its tray item's old action when it
cannot be built, and ended by quitting. No window is ever shown."""

import logging
import sys
import threading
import time

from sloth.window_thread import WindowThread, serve_windows


class FakeServe:
    """Stands where Tk would: records what it is asked and builds each window, or not, as the test says."""

    def __init__(self, tk=True, failing=(), hold=None):
        self.tk = tk  # False: Tk itself cannot be had
        self.failing = set(failing)  # the windows that cannot be built
        self.hold = hold  # an event the thread waits for before serving, to ask while it is still starting
        self.runs = 0
        self.requests = []
        self.built = []
        self.ended = threading.Event()

    def __call__(self, builders, requests, settle):
        self.runs += 1
        tried = set()
        try:
            if self.hold is not None:
                self.hold.wait(5)
            if not self.tk:
                return
            while True:
                request = requests.get(timeout=5)
                self.requests.append(request)
                kind, name, argument = request
                if kind == "quit":
                    return
                if name in tried:
                    continue
                tried.add(name)
                if name in self.failing:
                    settle(name, False)
                    continue
                builders[name]("toplevel", 1.0)
                self.built.append(name)
                settle(name, True)
        finally:
            self.ended.set()


def thread_with(serve):
    opened = []
    windows = WindowThread(serve, wait_seconds=5)
    show_words = windows.add("pronunciations", lambda master, scale: "drawn",
                             lambda: opened.append("pronunciations file"))
    show_keys = windows.add("shortcuts", lambda master, scale: "drawn", lambda: opened.append("settings file"))
    return windows, show_words, show_keys, opened


def test_a_window_is_built_once_and_asked_again_through_the_queue():
    serve = FakeServe()
    windows, show_words, _, opened = thread_with(serve)
    show_words()
    show_words()
    show_words()
    windows.stop()
    assert serve.ended.is_set() and serve.runs == 1 and serve.built == ["pronunciations"]
    assert serve.requests == [("show", "pronunciations", None)] * 3 + [("quit", None, None)] and opened == []


def test_what_to_open_on_travels_with_its_request_the_first_time_and_after():
    serve = FakeServe()
    windows, show_words, _, opened = thread_with(serve)
    show_words("GitHub")  # the first: it starts the thread, and the window is built on it
    show_words()  # the tray item: nothing to open on
    show_words("Kubernetes")
    windows.stop()
    assert serve.runs == 1 and opened == []
    assert serve.requests == [("show", "pronunciations", "GitHub"), ("show", "pronunciations", None),
                              ("show", "pronunciations", "Kubernetes"), ("quit", None, None)]


def test_two_windows_live_on_the_one_thread_and_opening_one_does_not_touch_the_other():
    serve = FakeServe()
    windows, show_words, show_keys, opened = thread_with(serve)
    show_words()
    show_keys()
    show_words("Ctrl")
    show_keys()
    windows.stop()
    assert serve.runs == 1 and serve.built == ["pronunciations", "shortcuts"] and opened == []
    assert [request[1] for request in serve.requests] == ["pronunciations", "shortcuts", "pronunciations", "shortcuts",
                                                           None]


def test_a_window_that_cannot_be_built_does_its_old_action_each_time_and_is_tried_once():
    serve = FakeServe(failing={"shortcuts"})
    windows, show_words, show_keys, opened = thread_with(serve)
    show_keys()
    show_keys()
    show_words("GitHub")  # the other window is still built and shown
    show_keys()
    windows.stop()
    assert opened == ["settings file"] * 3 and serve.built == ["pronunciations"]
    assert [request[1] for request in serve.requests] == ["shortcuts", "pronunciations", None]


def test_without_tk_every_window_does_its_old_action_each_time_and_tk_is_tried_once():
    serve = FakeServe(tk=False)
    windows, show_words, show_keys, opened = thread_with(serve)
    show_words()
    show_keys()
    show_words("GitHub")  # a word changes nothing: the file has no place to open on
    assert opened == ["pronunciations file", "settings file", "pronunciations file"] and serve.runs == 1
    windows.stop()


def test_a_serve_that_raises_is_logged_and_the_old_action_done(caplog):
    def broken(builders, requests, settle):
        raise RuntimeError("no display")

    windows, show_words, _, opened = thread_with(broken)
    with caplog.at_level(logging.ERROR):
        show_words()
    assert opened == ["pronunciations file"] and "window thread" in caplog.text


def test_asking_while_it_is_still_being_built_waits_for_it_and_opens_nothing():
    hold = threading.Event()
    serve = FakeServe(hold=hold)
    windows, show_words, show_keys, opened = thread_with(serve)
    first = threading.Thread(target=show_words)
    first.start()
    while windows._thread is None:  # the first has started the thread
        time.sleep(0.005)
    show_words("Ctrl")  # still starting: this one is answered by the window that is coming
    hold.set()
    first.join(5)
    windows.stop()
    assert opened == [] and serve.requests == [("show", "pronunciations", None), ("show", "pronunciations", "Ctrl"),
                                               ("quit", None, None)]


def test_stopping_a_thread_never_asked_for_does_nothing():
    serve = FakeServe()
    windows, _, _, _ = thread_with(serve)
    windows.stop()
    assert serve.runs == 0


def test_without_tkinter_no_window_is_made_and_this_is_logged_once(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "tkinter", None)  # what `import tkinter` meets on a Python without it
    settled = []
    with caplog.at_level(logging.ERROR):
        thread = threading.Thread(target=serve_windows, args=({}, None, lambda name, built: settled.append(name)))
        thread.start()  # its own thread: it makes the thread it runs on aware of the display's scale
        thread.join(5)
    assert settled == []
    assert [record.getMessage() for record in caplog.records] == [
        "the windows could not be made; the tray opens files instead"]
