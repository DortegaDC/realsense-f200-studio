"""The large view, with its mouse controls and what is drawn over the image."""

import tkinter as tk

import cv2
from PIL import Image, ImageTk

from ..depth_view import PALETTE
from ..i18n import tr
from .scenes import CloudScene, FlatScene
from .theme import ACCENT_DARK, BACKGROUND, BORDER, DANGER, MUTED_TEXT, TEXT

IMAGE_TYPES = ("RGB", "IR", "Depth", "XYZ", "3D")
AXIS_COLORS = ("#ff6b6b", "#5be37d", "#4aa8ff")
FLASH_MS = 130
NOTICE_MS = 2500


def image_type_label(key):
    return {
        "RGB": tr("Color"),
        "IR": tr("Infrared"),
        "Depth": tr("Depth"),
        "XYZ": "XYZ",
        "3D": "3D",
    }[key]


class ImageView(tk.Frame):
    """Show an OpenCV image or a point cloud, with messages and marks over it.

    The wheel zooms at the pointer and dragging with the right button moves the
    scene. Dragging with the left button turns a point cloud.
    ``on_zoom(factor)`` is called when the zoom changes (1 shows it all), and
    ``on_click(x, y)`` with the pixel of the image, or of the depth image in 3D,
    that was clicked. ``on_hover()`` is called when the pointer moves:
    ``pointed_pixel`` then returns the pixel below it.
    """

    def __init__(self, master, px, on_zoom, on_click, on_hover):
        # The frame is a border that turns red while recording.
        super().__init__(master, background=BACKGROUND, padx=px(4), pady=px(4))
        self._px = px
        self._on_zoom = on_zoom
        self._on_click = on_click
        self._on_hover = on_hover
        self._hover = None  # Position of the pointer while no button is pressed.
        self._hover_id = None
        self._markers = ()
        self._flat = FlatScene()
        self._cloud = CloudScene()
        self._scene = self._flat
        self._has_content = False
        self._scale = None  # DepthRange of the color scale.
        self._scale_photo = None
        self._pointer = None  # Last position of a pressed button.
        self._dragged = False
        self._render_id = None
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
        self._pointer_label = self._create_label(BACKGROUND)
        canvas.bind("<Motion>", self._move_pointer)
        canvas.bind("<Leave>", self._leave)
        for button in (1, 2, 3):
            canvas.bind("<ButtonPress-{}>".format(button), self._press)
        canvas.bind("<B1-Motion>", self._drag_left)
        canvas.bind("<ButtonRelease-1>", self._release_left)
        for button in (2, 3):
            canvas.bind("<B{}-Motion>".format(button), self._drag_right)
            canvas.bind("<ButtonRelease-{}>".format(button), self._release)

    def _create_label(self, color):
        return tk.Label(
            self.canvas, background=color, foreground="#ffffff",
            font=("Segoe UI Semibold", 12), padx=self._px(12), pady=self._px(5),
        )

    # ----- Content -----

    @property
    def image(self):
        """The image shown now, or a picture of the cloud; None with a message."""
        return self._scene.image if self._has_content else None

    def show(self, image):
        """Show a BGR or grayscale OpenCV image."""
        self._flat.image = image
        self._show_scene(self._flat)

    def show_cloud(self, cloud):
        """Show a ``PointCloud``, keeping the point of view."""
        self._cloud.set_cloud(cloud)
        self._show_scene(self._cloud)

    def _show_scene(self, scene):
        changed, self._scene = scene is not self._scene, scene
        self._has_content = True
        if scene.image is None:
            scene.resize(*self._canvas_size())
            scene.render()
        self._render()
        if changed:
            self._on_zoom(scene.zoom)

    def show_message(self, text):
        """Show a text instead of an image."""
        self._has_content = False
        self._photo = None
        self.canvas.itemconfigure(self._image_item, image="")
        self.canvas.itemconfigure(self._message_item, text=text)
        self._render()

    def set_markers(self, markers):
        """Mark points over the image: (x, y, text, color) in image pixels.

        In 3D, the pixels are those of the depth image.
        """
        self._markers = tuple(markers)
        self._draw_markers()

    def pointed_pixel(self):
        """Return the (x, y) pixel under the pointer, or None outside the image."""
        if self.image is None or self._hover is None:
            return None
        return self._scene.pixel_at(*self._hover)

    def set_pointer_text(self, text):
        """Show a text beside the pointer, or hide it with ``None``."""
        if text is None or self._hover is None:
            self._pointer_label.place_forget()
            self.canvas.configure(cursor="")
            return
        label, gap = self._pointer_label, self._px(16)
        label.configure(text=text)
        x, y = self._hover
        # On the side of the pointer that has room.
        right = x + gap + label.winfo_reqwidth() <= self.canvas.winfo_width()
        below = y + gap + label.winfo_reqheight() <= self.canvas.winfo_height()
        label.place(
            x=x + gap if right else x - gap, y=y + gap if below else y - gap,
            anchor=(tk.N if below else tk.S) + (tk.W if right else tk.E),
        )
        self.canvas.configure(cursor="crosshair")

    def set_scale(self, limits):
        """Show the distances of the colors of a ``DepthRange``, or hide them."""
        if limits != self._scale:
            self._scale = limits
            self._draw_scale()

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

    def _render(self):
        """Draw the scene at the current size of the canvas."""
        self._cancel_render()
        width, height = self._canvas_size()
        for scene in (self._flat, self._cloud):
            scene.resize(width, height)
        if self.image is None:
            self.canvas.coords(self._message_item, width / 2, height / 2)
        else:
            visible = self._scene.render()
            if visible.ndim == 2:
                picture = Image.fromarray(visible)
            else:
                picture = Image.fromarray(cv2.cvtColor(visible, cv2.COLOR_BGR2RGB))
            self._draw(picture)
            self.canvas.coords(self._image_item, width / 2, height / 2)
        self._draw_markers()
        self._draw_scale()
        self._draw_axes()

    def _render_soon(self):
        """Draw once after several movements of the mouse."""
        if self._render_id is None:
            self._render_id = self.after_idle(self._render)

    def _cancel_render(self):
        if self._render_id is not None:
            self.after_cancel(self._render_id)
            self._render_id = None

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

    def _draw_markers(self):
        self.canvas.delete("marker")
        if self.image is None:
            return
        for x, y, text, color in self._markers:
            position = self._scene.position_of(x, y)
            if position is not None:
                self._draw_marker(*position, text, color)

    def _draw_scale(self):
        """Draw the color scale with its distances, at the right side."""
        canvas, px = self.canvas, self._px
        canvas.delete("scale")
        limits = self._scale
        if self.image is None or limits is None:
            return
        width, height = self._canvas_size()
        length = min(px(260), height - px(90))
        if length < px(80):
            return
        right, top = width - px(16), (height - length) // 2
        bar = px(14)
        if self._scale_photo is None or self._scale_photo.height() != length:
            # The farthest distance is at the top.
            colors = cv2.resize(
                PALETTE[::-1, None, ::-1], (bar, length), interpolation=cv2.INTER_AREA
            )
            self._scale_photo = ImageTk.PhotoImage(Image.fromarray(colors))
        canvas.create_rectangle(
            right - bar - px(58), top - px(28), right + px(8), top + length + px(12),
            fill=BACKGROUND, outline=BORDER, tags="scale",
        )
        canvas.create_text(
            right - bar - px(25), top - px(16), text="mm", fill=MUTED_TEXT,
            font=("Segoe UI", 9), tags="scale",
        )
        canvas.create_image(
            right - bar, top, image=self._scale_photo, anchor=tk.NW, tags="scale"
        )
        span = limits.far_mm - limits.near_mm
        decimals = 0 if span >= 20 else 1
        for number in range(6):
            y = top + length * number / 5
            distance = limits.far_mm - span * number / 5
            canvas.create_line(
                right - bar - px(5), y, right - bar, y, fill=TEXT, tags="scale"
            )
            canvas.create_text(
                right - bar - px(9), y, anchor=tk.E, fill=TEXT, font=("Segoe UI", 9),
                text="{:.{}f}".format(distance, decimals), tags="scale",
            )

    def _draw_axes(self):
        """Draw which way X, Y, and Z point in the 3D view."""
        canvas, px = self.canvas, self._px
        canvas.delete("axes")
        if self.image is None or self._scene is not self._cloud:
            return
        x, y, length = px(50), self._canvas_size()[1] - px(50), px(30)
        for name, color, (dx, dy) in zip("XYZ", AXIS_COLORS, self._cloud.axes()):
            canvas.create_line(
                x, y, x + dx * length, y + dy * length, fill=color, width=px(2),
                tags="axes",
            )
            canvas.create_text(
                x + dx * (length + px(9)), y + dy * (length + px(9)), text=name,
                fill=color, font=("Segoe UI Semibold", 9), tags="axes",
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
        # Keep the text inside when the point is at the top or the bottom.
        margin = px(18)
        inside = max(margin, min(canvas.winfo_height() - margin, y))
        canvas.move(label, 0, inside - y)
        x1, y1, x2, y2 = canvas.bbox(label)
        box = canvas.create_rectangle(
            x1 - px(7), y1 - px(3), x2 + px(7), y2 + px(3), fill=BACKGROUND,
            outline=color, tags="marker",
        )
        canvas.tag_lower(box, label)

    # ----- Mouse -----

    def reset_view(self):
        """Show the whole image, or the cloud from the front."""
        self._flat.reset()
        self._cloud.reset()
        self._on_zoom(self._scene.zoom)
        self._render()

    def look_from(self, name):
        """Look at the cloud from one of ``CLOUD_VIEWS``."""
        self._cloud.look_from(name)
        self._on_zoom(self._scene.zoom)
        self._render()

    def _on_wheel(self, event):
        if self.image is None or not event.delta:
            return "break"
        self._scene.zoom_at(1.2 ** (event.delta / 120.0), event.x, event.y)
        self._on_zoom(self._scene.zoom)
        self._render_soon()
        return "break"

    def _move_pointer(self, event):
        self._hover = (event.x, event.y)
        if self._hover_id is None:  # Report several movements only once.
            self._hover_id = self.after_idle(self._report_hover)

    def _report_hover(self):
        self._hover_id = None
        self._on_hover()

    def _leave(self, event):
        self._hover = None
        self._on_hover()

    def _press(self, event):
        self._pointer = (event.x, event.y)
        self._dragged = False

    def _drag(self, event, action):
        """Pass a movement on, ignoring small ones that are part of a click."""
        if self.image is None or self._pointer is None:
            return
        dx, dy = event.x - self._pointer[0], event.y - self._pointer[1]
        if not self._dragged and max(abs(dx), abs(dy)) < self._px(4):
            return
        if not self._dragged:
            self._dragged = True
            self._hover = None
            self._on_hover()  # Hides the distance during the movement.
        self._pointer = (event.x, event.y)
        self.canvas.configure(cursor="fleur")
        action(dx, dy)
        self._render_soon()

    def _drag_left(self, event):
        if self._scene.can_rotate:
            self._drag(event, self._scene.rotate)

    def _drag_right(self, event):
        self._drag(event, self._scene.move)

    def _release_left(self, event):
        clicked = self._pointer is not None and not self._dragged
        self._release(event)
        if clicked and self.image is not None:
            pixel = self._scene.pixel_at(event.x, event.y)
            if pixel is not None:
                self._on_click(*pixel)

    def _release(self, event):
        self._pointer = None
        self._dragged = False
        self.canvas.configure(cursor="")
        self._move_pointer(event)
