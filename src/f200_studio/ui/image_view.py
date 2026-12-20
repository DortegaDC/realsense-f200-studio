"""The large image, with zoom, movement, and messages over it."""

import tkinter as tk

import cv2
import numpy as np
from PIL import Image, ImageTk

from ..i18n import tr
from .theme import ACCENT_DARK, BACKGROUND, DANGER, MUTED_TEXT

IMAGE_TYPES = ("RGB", "IR", "Depth", "XYZ")
MAX_ZOOM = 5.0
FLASH_MS = 130
NOTICE_MS = 2500


def image_type_label(key):
    return {
        "RGB": tr("Color"),
        "IR": tr("Infrared"),
        "Depth": tr("Depth"),
        "XYZ": "XYZ",
    }[key]


class ImageView(tk.Frame):
    """Show one OpenCV image fitted to the available space.

    The wheel zooms at the pointer and the right button moves the image.
    ``on_zoom(factor)`` is called when the zoom changes (1 shows it all), and
    ``on_click(x, y)`` with the image pixel selected with the left button.
    """

    def __init__(self, master, px, on_zoom, on_click):
        # The frame is a border that turns red while recording.
        super().__init__(master, background=BACKGROUND, padx=px(4), pady=px(4))
        self.image = None
        self.zoom = 1.0
        self._px = px
        self._on_zoom = on_zoom
        self._on_click = on_click
        self._markers = ()
        self._pan_x = self._pan_y = 0.0
        self._pan_anchor = None
        self._photo = None
        self._photo_format = None
        self._notice_after_id = None

        self.canvas = canvas = tk.Canvas(
            self, background="#080a0e", highlightthickness=0, borderwidth=0
        )
        canvas.pack(fill=tk.BOTH, expand=True)
        self._image_item = canvas.create_image(0, 0, anchor=tk.CENTER)
        self._message_item = canvas.create_text(
            0, 0, fill=MUTED_TEXT, font=("Segoe UI", 11), justify=tk.CENTER,
            width=px(500),
        )
        self._badge = self._create_label(DANGER)
        self._notice = self._create_label(ACCENT_DARK)

        canvas.bind("<Configure>", lambda event: self._render())
        canvas.bind("<MouseWheel>", self._on_wheel)
        canvas.bind("<ButtonPress-1>", self._click)
        canvas.bind("<ButtonPress-3>", self._start_pan)
        canvas.bind("<B3-Motion>", self._drag_pan)
        canvas.bind("<ButtonRelease-3>", self._end_pan)

    def _create_label(self, color):
        return tk.Label(
            self.canvas, background=color, foreground="#ffffff",
            font=("Segoe UI Semibold", 12), padx=self._px(12), pady=self._px(5),
        )

    # ----- Content -----

    def show(self, image):
        """Show a BGR or grayscale OpenCV image."""
        self.image = image
        self._render()

    def show_message(self, text):
        """Show a text instead of an image."""
        self.image = None
        self._photo = None
        self.canvas.itemconfigure(self._image_item, image="")
        self.canvas.itemconfigure(self._message_item, text=text)
        self._render()

    def set_markers(self, markers):
        """Mark points over the image: (x, y, text, color) in image pixels."""
        self._markers = tuple(markers)
        self._draw_markers()

    def set_recording(self, text):
        """Show the recording sign with this text, or hide it with ``None``."""
        self.configure(background=BACKGROUND if text is None else DANGER)
        if text is None:
            self._badge.place_forget()
        else:
            self._badge.configure(text=text)
            self._badge.place(x=self._px(12), y=self._px(12))

    def show_notice(self, text, good=True):
        """Show over the image, for a moment, that something was done or not."""
        if self._notice_after_id is not None:
            self.after_cancel(self._notice_after_id)
        if good:
            self._notice.configure(text="\u2713  " + text, background=ACCENT_DARK)
        else:
            self._notice.configure(text=text, background=DANGER)
        self._notice.place(relx=0.5, y=self._px(12), anchor=tk.N)
        self._notice_after_id = self.after(NOTICE_MS, self._hide_notice)

    def _hide_notice(self):
        self._notice_after_id = None
        self._notice.place_forget()

    def flash(self, then):
        """Flash like a camera, and then call ``then()``."""
        cover = tk.Frame(self.canvas, background="#ffffff")
        cover.place(relwidth=1, relheight=1)

        def finish():
            cover.destroy()
            then()

        self.after(FLASH_MS, finish)

    # ----- Drawing -----

    def _canvas_size(self):
        return max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())

    def _scale(self):
        """Return screen pixels per image pixel."""
        canvas_width, canvas_height = self._canvas_size()
        height, width = self.image.shape[:2]
        return min(canvas_width / width, canvas_height / height) * self.zoom

    def _render(self):
        canvas_width, canvas_height = self._canvas_size()
        center_x, center_y = canvas_width / 2, canvas_height / 2
        if self.image is None:
            self.canvas.coords(self._message_item, center_x, center_y)
            self._draw_markers()
            return

        scale = self._scale()
        height, width = self.image.shape[:2]
        scaled_width = max(1, round(width * scale))
        scaled_height = max(1, round(height * scale))
        # Only the visible part is enlarged, so zooming costs no more time.
        view_width = min(scaled_width, canvas_width)
        view_height = min(scaled_height, canvas_height)
        margin_x = (scaled_width - view_width) / 2
        margin_y = (scaled_height - view_height) / 2
        self._pan_x = max(-margin_x, min(margin_x, self._pan_x))
        self._pan_y = max(-margin_y, min(margin_y, self._pan_y))
        if margin_x or margin_y:
            # Align the pixel centers, as cv2.resize does.
            offset = (scale - 1) / 2
            transform = np.float32([
                [scale, 0, offset - margin_x + self._pan_x],
                [0, scale, offset - margin_y + self._pan_y],
            ])
            visible = cv2.warpAffine(
                self.image, transform, (view_width, view_height),
                flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
            )
        else:
            method = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
            visible = cv2.resize(
                self.image, (view_width, view_height), interpolation=method
            )

        if visible.ndim == 2:
            picture = Image.fromarray(visible)
        else:
            picture = Image.fromarray(cv2.cvtColor(visible, cv2.COLOR_BGR2RGB))
        self._draw(picture)
        self.canvas.coords(self._image_item, center_x, center_y)
        self._draw_markers()

    def _draw(self, picture):
        """Copy the picture to the canvas, reusing the previous memory."""
        photo_format = (picture.mode, picture.size)
        if self._photo is not None and self._photo_format == photo_format:
            self._photo.paste(picture)
            return
        self._photo = ImageTk.PhotoImage(picture)
        self._photo_format = photo_format
        self.canvas.itemconfigure(self._message_item, text="")
        self.canvas.itemconfigure(self._image_item, image=self._photo)

    def _image_origin(self):
        """Return where the top left corner of the image is in the canvas."""
        canvas_width, canvas_height = self._canvas_size()
        height, width = self.image.shape[:2]
        scale = self._scale()
        return (
            (canvas_width - width * scale) / 2 + self._pan_x,
            (canvas_height - height * scale) / 2 + self._pan_y,
        )

    def _draw_markers(self):
        self.canvas.delete("marker")
        if self.image is None or not self._markers:
            return
        scale = self._scale()
        left, top = self._image_origin()
        for x, y, text, color in self._markers:
            self._draw_marker(
                left + (x + 0.5) * scale, top + (y + 0.5) * scale, text, color
            )

    def _draw_marker(self, x, y, text, color):
        """Draw a cross in a circle, with its text on the side that has room."""
        canvas, px = self.canvas, self._px
        radius, gap = px(9), px(3)
        canvas.create_oval(
            x - radius, y - radius, x + radius, y + radius, outline=color,
            width=px(2), tags="marker",
        )
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            canvas.create_line(
                x + dx * gap, y + dy * gap, x + dx * px(15), y + dy * px(15),
                fill=color, width=px(2), tags="marker",
            )
        label = canvas.create_text(
            x + px(26), y, text=text, anchor=tk.W, fill="#ffffff",
            font=("Segoe UI Semibold", 11), tags="marker",
        )
        if canvas.bbox(label)[2] + px(8) > canvas.winfo_width():
            canvas.itemconfigure(label, anchor=tk.E)
            canvas.coords(label, x - px(26), y)
        x1, y1, x2, y2 = canvas.bbox(label)
        box = canvas.create_rectangle(
            x1 - px(7), y1 - px(3), x2 + px(7), y2 + px(3), fill=BACKGROUND,
            outline=color, tags="marker",
        )
        canvas.tag_lower(box, label)

    def _click(self, event):
        if self.image is None:
            return
        left, top = self._image_origin()
        x = int((event.x - left) // self._scale())
        y = int((event.y - top) // self._scale())
        height, width = self.image.shape[:2]
        if 0 <= x < width and 0 <= y < height:
            self._on_click(x, y)

    # ----- Zoom and movement -----

    def reset_view(self):
        """Show the whole image."""
        self.zoom = 1.0
        self._pan_x = self._pan_y = 0.0
        self._pan_anchor = None
        self._on_zoom(self.zoom)
        self._render()

    def _on_wheel(self, event):
        if self.image is None or not event.delta:
            return "break"
        zoom = max(1.0, min(MAX_ZOOM, self.zoom * 1.2 ** (event.delta / 120.0)))
        if zoom != self.zoom:
            # Keep the point under the pointer in the same place.
            canvas_width, canvas_height = self._canvas_size()
            pointer_x = event.x - canvas_width / 2
            pointer_y = event.y - canvas_height / 2
            change = zoom / self.zoom
            self._pan_x = pointer_x - (pointer_x - self._pan_x) * change
            self._pan_y = pointer_y - (pointer_y - self._pan_y) * change
            self.zoom = zoom
            self._on_zoom(zoom)
            self._render()
        return "break"

    def _start_pan(self, event):
        if self.image is not None and self.zoom > 1.0:
            self._pan_anchor = (event.x - self._pan_x, event.y - self._pan_y)
            self.canvas.configure(cursor="fleur")

    def _drag_pan(self, event):
        if self._pan_anchor is not None:
            self._pan_x = event.x - self._pan_anchor[0]
            self._pan_y = event.y - self._pan_anchor[1]
            self._render()

    def _end_pan(self, event):
        self._pan_anchor = None
        self.canvas.configure(cursor="")
