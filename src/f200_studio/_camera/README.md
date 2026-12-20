# Bundled camera components

These files let F200 Studio use the camera without building anything.

| Component | Origin | License |
| --- | --- | --- |
| `realsense.dll`, `rs.h` | https://github.com/IntelRealSense/librealsense, commit `7332ecadc057552c178addd577d24a2756f8789a` | Apache-2.0 (`LICENSE.librealsense.txt`) |
| `pyrealsense/` 2.2 | https://github.com/toinsson/pyrealsense | Apache-2.0 (`LICENSE.pyrealsense.txt`) |

Changes: `realsense.dll` was built for 64-bit Windows after adding the
`<chrono>`, `<functional>` and `<stdexcept>` includes to `src/types.h`, which
newer compilers require. `pyrealsense/rsutilwrapper.cp311-win_amd64.pyd` was
compiled for 64-bit Python 3.11.

The Intel camera driver is proprietary and is **not** included here.
