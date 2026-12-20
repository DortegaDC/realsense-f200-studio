"""Playback of a recording at its captured speed, without any interface."""

import time

import cv2

# After a longer stall, such as an open dialog, playback continues from where it
# was. After a shorter one it skips frames to keep the captured speed.
MAX_DELAY_MS = 250


def frame_times(timestamps, frames, fps):
    """Return when to show each frame, using capture times when usable."""
    times = [timestamps.get(index) for index in range(frames)]
    if None in times or any(
        later < earlier for earlier, later in zip(times, times[1:])
    ):
        return [index * 1000.0 / fps for index in range(frames)]
    return times


class Player:
    """Play a ``Sequence`` and report each frame to show.

    ``scheduler`` is any Tk widget: its ``after`` method runs the next step.
    The callbacks are ``on_frame(frame)``, ``on_state()`` when playback starts or
    stops, and ``on_error(exception)``.
    """

    def __init__(self, sequence, scheduler, on_frame, on_state, on_error):
        self.sequence = sequence
        self.index = 0
        self.paused = True
        self._scheduler = scheduler
        self._on_frame = on_frame
        self._on_state = on_state
        self._on_error = on_error
        self._times = frame_times(
            sequence.timestamps_ms, sequence.frame_count, sequence.fps
        )
        self._clock_start = None  # Clock value that corresponds to time 0.
        self._after_id = None
        self._resume_after_seek = None

    @property
    def last_index(self):
        return self.sequence.frame_count - 1

    @property
    def position(self):
        """Position from 0 (start) to 1 (end)."""
        return self.index / max(1, self.last_index)

    @property
    def elapsed_ms(self):
        return self._times[self.index] - self._times[0]

    @property
    def duration_ms(self):
        return self._times[-1] - self._times[0]

    def play(self):
        """Play from the current frame, or from the start after the end."""
        if not self.paused:
            return
        if self.index >= self.last_index:
            self.index = 0
        self.paused = False
        self._clock_start = None
        self._show_frame()
        self._on_state()

    def pause(self):
        self._cancel()
        if not self.paused:
            self.paused = True
            self._on_state()

    def toggle(self):
        if self.paused:
            self.play()
        else:
            self.pause()

    def step(self, frames):
        """Pause and move some frames forward, or backward if negative."""
        self.pause()
        self.index = min(self.last_index, max(0, self.index + frames))
        self._show_frame()

    def seek(self, position):
        """Move to a position (0 to 1) while the timeline is being dragged."""
        if self._resume_after_seek is None:
            self._resume_after_seek = not self.paused
        self.step(round(position * self.last_index) - self.index)

    def end_seek(self):
        """Continue playing if the recording was playing before ``seek``."""
        resume, self._resume_after_seek = self._resume_after_seek, None
        if resume and self.index < self.last_index:
            self.play()

    def close(self):
        self._cancel()
        self.paused = True
        self.sequence.close()

    def _cancel(self):
        if self._after_id is not None:
            self._scheduler.after_cancel(self._after_id)
            self._after_id = None

    def _show_frame(self):
        """Show the current frame and schedule the next one."""
        try:
            self._on_frame(self.sequence.get_frame(self.index))
        except (OSError, ValueError, cv2.error) as exc:
            self.pause()
            self._on_error(exc)
            return
        if self.paused:
            return
        if self.index >= self.last_index:
            self.pause()
            return
        now_ms = time.perf_counter() * 1000.0
        if self._clock_start is None:
            self._clock_start = now_ms - self._times[self.index]
        due_ms = self._clock_start + self._times[self.index + 1]
        self._after_id = self._scheduler.after(
            max(1, round(due_ms - now_ms)), self._advance
        )

    def _advance(self):
        self._after_id = None
        self.index += 1
        elapsed_ms = time.perf_counter() * 1000.0 - self._clock_start
        late_ms = elapsed_ms - self._times[self.index]
        if late_ms > MAX_DELAY_MS:
            self._clock_start += late_ms
        else:
            while (
                self.index < self.last_index
                and self._times[self.index + 1] <= elapsed_ms
            ):
                self.index += 1
        self._show_frame()
