# RTDMS eating recognition

Python component for recognizing NORMAL, EATING and DRINKING from a center-mirror NIR camera.
UNCERTAIN is reserved for runtime quality and evidence checks. The deployment target is
Raspberry Pi 5 CPU using ONNX Runtime. Fusion owns production alerts.

| Path | Purpose |
| --- | --- |
| `configs/` | Camera, inference and training defaults |
| `src/rtdms_eating/` | Shared preprocessing, configuration, logging and camera sources |
| `tests/` | Config, preprocessing and capture checks |
| `data/` | Data storage and provenance policy |
| `docs/` | [Architecture](docs/ARCHITECTURE.md) and [work-package plan](docs/PLAN.md) |

From this directory, run the gates with the project's Python environment. The pytest config
adds `src/` to the import path.

```powershell
$python = 'C:\Users\youss\venvs\rtdms-train\Scripts\python.exe'
& $python -m pytest -q
& $python -m ruff check src tests
& $python -m ruff format --check src tests
```

Install Picamera2 via Raspberry Pi OS apt (`python3-picamera2`) when running the future Pi app.
The `pi` extra supplies ONNX Runtime.

| Work package | Status |
| --- | --- |
| WP1 scaffold, preprocessing and camera interfaces | Done |
| WP2–WP3 data and training | Pending |
| WP4 temporal filter and event scoring | Pending |
| WP5–WP7 webcam, ONNX and Pi deployment | Pending |
| WP8–WP9 targeted improvements and final integration | Pending |
