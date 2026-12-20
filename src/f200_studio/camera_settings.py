"""Camera settings shown in the application, with their explanations.

Texts are in English here and are translated by ``i18n``. ``key`` is the name
saved in recordings and shots, so it must not change.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CameraSetting:
    key: str
    option: str
    group: str
    label: str
    help: str
    startup: float | None = None  # Applied when the camera starts.
    switch: bool = False
    automatic: str | None = None  # Switch that controls this value when on.


DEPTH = "Depth"
COLOR = "Color image"

CAMERA_SETTINGS = (
    CameraSetting(
        "Accuracy", "RS_OPTION_F200_ACCURACY", DEPTH, "Accuracy",
        "Selects how many light patterns the camera projects for each depth "
        "image. More patterns measure more accurately, but can reduce the "
        "depth frame rate.",
        startup=2,
    ),
    CameraSetting(
        "FilterOption", "RS_OPTION_F200_FILTER_OPTION", DEPTH, "Filter",
        "Selects one of the camera's 8 built-in filters for the depth image. "
        "Each number is a different filter, not a strength: try them and "
        "compare noise and detail at your distance.",
        startup=5,
    ),
    CameraSetting(
        "LaserPower", "RS_OPTION_F200_LASER_POWER", DEPTH, "Laser power",
        "Power of the infrared projector used to measure depth. 0 turns it off, "
        "so there is no depth. Reduce it if nearby or shiny objects are "
        "overexposed; increase it for distant or dark objects.",
        startup=16,
    ),
    CameraSetting(
        "MotionRangeTradeOff", "RS_OPTION_F200_MOTION_RANGE", DEPTH,
        "Motion / range",
        "Balance between movement and distance. Low values capture moving "
        "objects better; high values measure farther away.",
        startup=0,
    ),
    CameraSetting(
        "DepthConfidenceThreshold", "RS_OPTION_F200_CONFIDENCE_THRESHOLD", DEPTH,
        "Minimum confidence",
        "How reliable a depth point must be to be kept. High values remove "
        "more doubtful points and leave more holes; low values keep more "
        "points, with more errors.",
        startup=6,
    ),
    CameraSetting(
        "ColorAutoExposure", "RS_OPTION_COLOR_ENABLE_AUTO_EXPOSURE", COLOR,
        "Automatic exposure",
        "The camera adjusts the brightness of the color image to the light. "
        "Turn it off to set the exposure yourself.",
        switch=True,
    ),
    CameraSetting(
        "ColorExposure", "RS_OPTION_COLOR_EXPOSURE", COLOR, "Exposure",
        "How long each color image collects light. High values are brighter, but "
        "moving objects look blurred. Turn off automatic exposure to change it.",
        automatic="ColorAutoExposure",
    ),
    CameraSetting(
        "ColorGain", "RS_OPTION_COLOR_GAIN", COLOR, "Gain",
        "Amplifies the color signal to brighten dark scenes. High values add "
        "noise.",
    ),
    CameraSetting(
        "ColorBrightness", "RS_OPTION_COLOR_BRIGHTNESS", COLOR, "Brightness",
        "Makes the whole color image lighter or darker.",
    ),
    CameraSetting(
        "ColorContrast", "RS_OPTION_COLOR_CONTRAST", COLOR, "Contrast",
        "Difference between the light and dark areas of the color image.",
    ),
    CameraSetting(
        "ColorSaturation", "RS_OPTION_COLOR_SATURATION", COLOR, "Saturation",
        "Intensity of the colors. Low values look closer to black and white.",
    ),
    CameraSetting(
        "ColorSharpness", "RS_OPTION_COLOR_SHARPNESS", COLOR, "Sharpness",
        "Emphasizes edges in the color image. High values can also emphasize "
        "noise.",
    ),
    CameraSetting(
        "ColorGamma", "RS_OPTION_COLOR_GAMMA", COLOR, "Gamma",
        "Changes the brightness of the midtones, with less effect on black and "
        "white.",
    ),
    CameraSetting(
        "ColorHue", "RS_OPTION_COLOR_HUE", COLOR, "Hue",
        "Shifts all the colors of the image. 0 leaves them unchanged.",
    ),
    CameraSetting(
        "ColorAutoWhiteBalance", "RS_OPTION_COLOR_ENABLE_AUTO_WHITE_BALANCE", COLOR,
        "Automatic white balance",
        "The camera corrects the color of the light so that white looks white. "
        "Turn it off to set it yourself.",
        switch=True,
    ),
    CameraSetting(
        "ColorWhiteBalance", "RS_OPTION_COLOR_WHITE_BALANCE", COLOR, "White balance",
        "Adjusts the color image to the color of the light, from warm to cool. "
        "Turn off automatic white balance to change it.",
        automatic="ColorAutoWhiteBalance",
    ),
    CameraSetting(
        "ColorBacklightCompensation", "RS_OPTION_COLOR_BACKLIGHT_COMPENSATION",
        COLOR, "Backlight compensation",
        "Brightens the subject when there is a strong light behind it.",
    ),
)

SETTINGS_BY_KEY = {setting.key: setting for setting in CAMERA_SETTINGS}
