"""The window thread's sharpness: one thread made aware and the others left as they were, without a window."""

import threading

from sloth.win import dpi


def in_a_thread(work):
    result = []
    thread = threading.Thread(target=lambda: result.append(work()))
    thread.start()
    thread.join()
    return result[0]


def test_only_the_calling_thread_is_made_per_monitor_aware():
    before = dpi.thread_awareness()
    assert in_a_thread(lambda: (dpi.make_thread_aware(), dpi.thread_awareness())) == (True, 2)
    assert dpi.thread_awareness() == before


def test_the_work_area_is_a_rectangle_in_the_threads_pixels():
    left, top, right, bottom = in_a_thread(lambda: (dpi.make_thread_aware(), dpi.work_area())[1])
    assert right > left and bottom > top


def test_a_window_that_is_not_there_is_at_the_usual_scale():
    assert dpi.window_scale(0) == 1.0
