"""Distances to show and options of the depth and 3D views, above the image."""

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

from ..depth_view import AUTO, FIXED, WINDOW
from ..i18n import tr
from ..point_cloud import DISTANCE, IMAGE, INFRARED, PLAIN, XYZ
from .number_field import NumberField
from .widgets import Tooltip

# Lowest and highest values that can be chosen.
DISTANCE_LIMITS_MM = (50, 2000)
DEPTH_LIMITS_MM = (1, 2000)
CONTOUR_STEP_LIMITS_MM = (1, 500)
ANGLE_LIMITS_DEG = (-90, 90)


@dataclass
class CloudChoice:
    """Coloring requested for the point cloud."""

    coloring: str = IMAGE

    def usable(self, available):
        """Return the requested coloring, or the closest one that can be used."""
        for coloring in (self.coloring, INFRARED, PLAIN):
            if coloring in available:
                return coloring
        return self.coloring


class ViewOptions(ttk.Frame):
    """Select the distances to show, and change a ``DepthView`` and a ``CloudChoice``.

    ``measurements`` contains the label, the key, and the variable of each distance;
    ``on_measure()`` is called when one is selected. ``on_change()`` is called after
    the other changes, and ``on_look(name)`` to look at the cloud from one of
    ``CLOUD_VIEWS``.
    """

    def __init__(
        self, master, px, depth_view, cloud_choice, measurements, on_measure,
        on_change, on_look,
    ):
        super().__init__(master, padding=(px(10), px(6)))
        self._px = px
        self._view = depth_view
        self._choice = cloud_choice
        self._on_change = on_change
        self._mode = tk.StringVar(value=depth_view.mode)
        self._contours = tk.BooleanVar(value=depth_view.contours)
        self._hide_outside = tk.BooleanVar(value=depth_view.hide_outside)
        self._coloring = tk.StringVar(value=cloud_choice.coloring)
        self._coloring_buttons = {}
        self._build_measure_row(measurements, on_measure)
        self._build_cloud_row(on_look)
        self._build_range_row()
        self._build_contour_row()
        self._image_type = None
        self._show_rows()

    def _add_row(self):
        return ttk.Frame(self, padding=(0, self._px(2)))

    def _add_choice(self, row, variable, value, label, command, explanation):
        button = ttk.Radiobutton(
            row, text=label, value=value, variable=variable, command=command,
            style="Option.TRadiobutton",
        )
        button.pack(side=tk.LEFT, padx=(0, self._px(2)))
        Tooltip([button], explanation, self._px(320))
        return button

    def _add_title(self, row, text):
        ttk.Label(row, text=text, style="Muted.TLabel", width=9).pack(side=tk.LEFT)

    # ----- Rows -----

    def _build_measure_row(self, measurements, on_measure):
        row = self._add_row()
        row.pack(fill=tk.X)
        self._add_title(row, tr("Measure"))
        self._measure_buttons = []
        for label, key, variable in measurements:
            button = ttk.Checkbutton(
                row, text=label, variable=variable, command=on_measure
            )
            button.pack(side=tk.LEFT, padx=(self._px(6), self._px(10)))
            self._measure_buttons.append(button)
            Tooltip([button], lambda key=key: self._measure_help(key), self._px(320))
        contours = ttk.Checkbutton(
            row, text=tr("Contour lines"), variable=self._contours,
            command=self._change_marks,
        )
        contours.pack(side=tk.LEFT, padx=(self._px(6), 0))
        self._measure_buttons.append(contours)
        Tooltip(
            [contours],
            lambda: self._help_or_reason(
                tr("Lines that join the points at the same distance, like on a map.")
            ),
            self._px(320),
        )

    def _measure_help(self, key):
        return self._help_or_reason(
            "{}\n\n{}".format(
                tr(
                    "Real distance from the camera, in millimeters. It is updated with "
                    "every image."
                ),
                tr("Key {}", key),
            )
        )

    def _help_or_reason(self, text):
        """Return the explanation, or why distances cannot be used."""
        if self._measure_buttons[0].instate(["disabled"]):
            return tr(
                "This file does not include the data needed to measure in this image. "
                "Try Infrared or Depth."
            )
        return text

    def _build_cloud_row(self, on_look):
        self._cloud_row = row = self._add_row()
        self._add_title(row, tr("Points"))
        for value, label, explanation in (
            (PLAIN, tr("No color"), tr("Only light and shadow, to see the shape.")),
            (
                IMAGE, tr("Color"),
                tr(
                    "Colors of the color camera. Needs a file recorded with version "
                    "2.0, which includes the position of that camera."
                ),
            ),
            (INFRARED, tr("Infrared"), tr("Brightness seen by the infrared camera.")),
            (
                DISTANCE, tr("By distance"),
                tr("The same colors as the depth image."),
            ),
            (
                XYZ, "XYZ",
                tr(
                    "Each position in space has its own color: X from green to red, Y "
                    "from blue to yellow, and Z from dark to light. Needs the camera "
                    "calibration."
                ),
            ),
        ):
            self._coloring_buttons[value] = self._add_choice(
                row, self._coloring, value, label, self._change_coloring, explanation
            )
        for name, label in (
            ("top", tr("Top")), ("side", tr("Side")), ("front", tr("Front")),
        ):
            ttk.Button(
                row, text=label, style="Option.TButton",
                command=lambda name=name: on_look(name),
            ).pack(side=tk.RIGHT, padx=(self._px(4), 0))

    def _build_range_row(self):
        self._range_row = row = self._add_row()
        self._add_title(row, tr("Distances"))
        for value, label, explanation in (
            (
                AUTO, tr("Automatic"),
                tr(
                    "The colors cover all the distances of each image, from the "
                    "nearest to the farthest."
                ),
            ),
            (
                WINDOW, tr("Window"),
                tr(
                    "All the colors are used around one distance, to see small "
                    "differences. Click an object to look at its distance."
                ),
            ),
            (
                FIXED, tr("Fixed scale"),
                tr(
                    "The same distance always has the same color, from 200 to 1200 "
                    "mm. Use it to compare images."
                ),
            ),
        ):
            self._add_choice(
                row, self._mode, value, label, self._change_mode, explanation
            )
        self._build_window_fields(row)
        self._hide_button = hide = ttk.Checkbutton(
            row, text=tr("Hide the rest"), variable=self._hide_outside,
            command=self._change_marks,
        )
        hide.pack(side=tk.LEFT, padx=(self._px(14), 0))
        Tooltip(
            [hide],
            tr(
                "Remove what is outside the window or the fixed scale. Otherwise, it "
                "is darker."
            ),
        )

    def _build_window_fields(self, row):
        """Create the numbers of the window, shown beside the modes."""
        self._window_fields = fields = ttk.Frame(row)
        self._center = self._add_field(
            fields, tr("Distance"), DISTANCE_LIMITS_MM, self._change_center,
            tr(
                "Distance at the middle of the window, measured forward from the "
                "camera. You can also click an object in the image."
            ),
        )
        self._width = self._add_field(
            fields, tr("Depth"), DEPTH_LIMITS_MM, self._change_width,
            tr("Millimeters that the colors cover. Less depth shows more detail."),
        )
        self._center.set(self._view.center_mm)
        self._width.set(self._view.width_mm)

    def _build_contour_row(self):
        """Create the numbers of the contour lines."""
        self._contour_row = row = self._add_row()
        self._add_title(row, tr("Contours"))
        self._contour_position = self._add_field(
            row, tr("Position"), DISTANCE_LIMITS_MM, self._change_contour_position,
            tr(
                "Distance of the main line, in magenta. Move it to see which points "
                "are at that distance."
            ),
        )
        self._contour_step = self._add_field(
            row, tr("Separation"), CONTOUR_STEP_LIMITS_MM, self._change_contour_step,
            tr(
                "Millimeters between one line and the next. With very few, the lines "
                "can be camera noise."
            ),
            per_pixel=0.25,  # Small values need finer changes.
        )
        self._contour_tilt = self._add_field(
            row, tr("Tilt"), ANGLE_LIMITS_DEG, self._change_contour_tilt,
            tr(
                "Angle of the lines up or down. With 0\u00b0 they join points at the "
                "same distance from the camera. If it looks down at a table, tilt them "
                "until none crosses the empty table: then they show heights over it."
            ),
            per_pixel=0.5, unit="\u00b0",
        )
        self._contour_turn = self._add_field(
            row, tr("Rotation"), ANGLE_LIMITS_DEG, self._change_contour_turn,
            tr(
                "Angle of the lines to the left or right, for example to follow a wall "
                "that is not in front of the camera."
            ),
            per_pixel=0.5, unit="\u00b0",
        )
        self._contour_position.set(self._view.contour_at_mm)
        self._contour_step.set(self._view.contour_step_mm)
        self._contour_tilt.set(self._view.contour_tilt_deg)
        self._contour_turn.set(self._view.contour_turn_deg)

    def _add_field(self, master, label, limits, on_change, explanation, **options):
        field = NumberField(
            master, self._px, label, limits, on_change, explanation, **options
        )
        field.pack(side=tk.LEFT, padx=(self._px(12), 0))
        return field

    # ----- State -----

    def update_state(self, image_type, colorings, can_measure):
        """Show the rows of an image type and enable what can be used."""
        for button in self._measure_buttons:
            button.state(["!disabled" if can_measure else "disabled"])
        if image_type != self._image_type:
            self._image_type = image_type
            self._show_rows()
        if image_type == "3D":
            for coloring, button in self._coloring_buttons.items():
                button.state(["!disabled" if coloring in colorings else "disabled"])
            self._coloring.set(self._choice.usable(colorings))

    def _show_rows(self):
        """Show only what applies to the image type and the mode."""
        in_cloud = self._image_type == "3D"
        in_depth = in_cloud or self._image_type == "Depth"
        for row, shown in (
            (self._cloud_row, in_cloud),
            (self._range_row, in_depth),
            (self._contour_row, self._view.contours),
        ):
            row.pack_forget()
            if shown:
                row.pack(fill=tk.X)
        self._window_fields.pack_forget()
        if self._view.mode == WINDOW:
            self._window_fields.pack(side=tk.LEFT, before=self._hide_button)
        # In automatic mode there is nothing outside.
        automatic = self._view.mode == AUTO
        self._hide_button.state(["disabled" if automatic else "!disabled"])

    def center_window(self, distance_mm):
        """Move the window to a distance and return whether it is being used."""
        if self._view.mode != WINDOW:
            return False
        self._view.center_mm = float(round(distance_mm))
        self._center.set(self._view.center_mm)
        return True

    # ----- Changes -----

    def _change_coloring(self):
        self._choice.coloring = self._coloring.get()
        self._on_change()

    def _change_mode(self):
        self._view.mode = self._mode.get()
        self._show_rows()
        self._on_change()

    def _change_marks(self):
        self._view.contours = self._contours.get()
        self._view.hide_outside = self._hide_outside.get()
        self._show_rows()
        self._on_change()

    def _change_center(self, value):
        self._view.center_mm = float(value)
        self._on_change()

    def _change_width(self, value):
        self._view.width_mm = float(value)
        self._on_change()

    def _change_contour_position(self, value):
        self._view.contour_at_mm = float(value)
        if not self._view.contour_planes.rotated:
            # The angles turn the main line around the point where it is now.
            self._view.contour_pivot_mm = float(value)
        self._on_change()

    def _change_contour_tilt(self, value):
        self._view.contour_tilt_deg = float(value)
        self._on_change()

    def _change_contour_turn(self, value):
        self._view.contour_turn_deg = float(value)
        self._on_change()

    def _change_contour_step(self, value):
        self._view.contour_step_mm = float(value)
        self._on_change()
