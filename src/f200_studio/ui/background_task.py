"""Slow work in another thread, so the window keeps responding."""

import threading


class BackgroundTask:
    """Run ``work(report)`` in a thread and deliver the outcome to the window.

    ``work`` calls ``report(...)`` to describe its progress. ``on_progress``
    receives the latest report (no arguments before the first one). Finally,
    ``on_success(result)`` or ``on_error(exception)`` is called. These three run
    in the window's thread, so they can use widgets.
    """

    POLL_MS = 200

    def __init__(self, root, work, on_progress, on_success, on_error):
        self._root = root
        self._work = work
        self._on_progress = on_progress
        self._on_success = on_success
        self._on_error = on_error
        self._progress = ()
        self._result = None
        self._error = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._poll()

    def _run(self):
        try:
            self._result = self._work(self._report)
        except Exception as exc:  # Shown to the user by on_error.
            self._error = exc

    def _report(self, *progress):
        self._progress = progress

    def _poll(self):
        if self._thread.is_alive():
            self._on_progress(*self._progress)
            self._root.after(self.POLL_MS, self._poll)
        elif self._error is not None:
            self._on_error(self._error)
        else:
            self._on_success(self._result)
