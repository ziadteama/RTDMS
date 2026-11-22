# Raspberry Pi 5 deployment

**Verification status:** The live app has not yet run on hardware. Measure the installed NoIR
camera and concurrent RTDMS workload before drawing conclusions about accuracy, latency or thermals.

## Install on Raspberry Pi OS Bookworm (64-bit)

Copy `models/eating/` to the Pi and run these commands from that directory. Place
`eating_v2.onnx` and `eating_gru_v2.onnx` with their matching JSON sidecars in
`artifacts/`. Include the camera YAML for the installed lens and any enabled calibration.

```bash
sudo apt update
sudo apt install python3-venv python3-picamera2 python3-opencv
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements-pi.txt
rpicam-hello --list-cameras
```

The venv exposes the apt-provided Picamera2 and OpenCV modules. The NumPy requirement keeps
NumPy 1.x compatibility with Bookworm's apt OpenCV. Picamera2 detects the sensor from the system.
Use `--index N` to choose another CSI camera and edit `width`, `height`, `fps` and the
optional `picamera2_controls` mapping in `configs/camera.yaml` for the installed sensor.
`picamera2_controls` may override `FrameRate`. CPU inference uses ONNX Runtime.

The live camera requests YUV420 with three buffers and `queue=False`. Slicing the Y plane
gives grayscale with no color conversion for NIR. Picamera2 copies the request array before
the request is released. The application holds one pending frame and overwrites it when a
new capture arrives.
See the [Picamera2 request implementation](https://github.com/raspberrypi/picamera2/blob/main/picamera2/request.py).

## Set the driver ROI

Set `drive_side` in `configs/camera.yaml` to match the vehicle. Calibrate with the camera
installed and configure lens undistortion first if needed. Select the box in the rectified
view when undistortion is enabled. Include the driver's mouth and typical hand positions,
allowing for the configured crop margin.

On a desktop, run `python scripts/calibrate_roi.py --source picamera2`, select the box,
and press Enter once the crop and model input look right. Over SSH, save the grid and
inspect it before choosing normalized coordinates in the displayed view.

```bash
python scripts/calibrate_roi.py --source picamera2 --headless --snapshot runs/roi-grid.jpg
python scripts/calibrate_roi.py --source picamera2 --headless \
  --box 0.30 0.10 0.95 1.00 --preview runs/roi-preview.jpg
```

The coordinates above illustrate the command syntax. Use the installed view's coordinates
and repeat the preview command with `--write` to apply them. The preview shows the crop and
the actual 224×224 input pixels before channel replication and normalization. Coordinates are
always stored in the LHD convention. With `drive_side: rhd`, calibration mirrors the visible
box before writing, and inference mirrors it back when cropping. The tool backs up the YAML
to `camera.yaml.bak` and replaces the single-line `box:` value under `roi:`.

## Run and measure

```bash
python scripts/run_pi.py --headless --log runs/pi.jsonl
python scripts/run_pi.py --display --log runs/pi-display.jsonl
python scripts/run_pi.py --headless --max-seconds 3600 --threads 2 --log runs/pi-soak.jsonl
```

The Pi app defaults to headless when neither `DISPLAY` nor `WAYLAND_DISPLAY` is set. Press
`q` or Esc in the display, or send SIGINT or SIGTERM to stop capture and close the event log.
For a frame-only INT8 trial, pass `--model artifacts/eating_int8.onnx` and use
`--inference-config` with a separate YAML that sets `temporal_model.enabled` to
`false`. Files append JSON Lines. Use a fresh
path for each soak. The default location is `runs/picamera2.jsonl` under the working directory.

Use the status rows to compare FPS, latency p50/p90, RSS and drop counts across the run.

```bash
python -c 'import json; print("t loop_fps infer_fps p50_ms p90_ms rss_bytes drops idle"); [print(*(r[k] for k in ("t","loop_fps","inference_fps","latency_p50_ms","latency_p90_ms","rss_bytes","dropped_frames","unchanged_reads"))) for r in map(json.loads, open("runs/pi-soak.jsonl")) if r["type"] == "status"]'
vcgencmd get_throttled
```

Loop FPS counts processed frames, including frames that fail quality. Inference FPS counts
model calls. Latency ends immediately after the temporal filter. It starts at host capture
return. `host_latency_ms` uses `time.perf_counter()` for both host timestamps. When available,
`capture_latency_ms` is the sensor-to-return duration computed in the separate
`CLOCK_BOOTTIME` domain from `SensorTimestamp`. `latency_ms` adds the two durations.
The measurement excludes rendering and logging. Status
percentiles use up to the last 4096 processed frames in each reporting window.
`dropped_frames` tracks observed capture index gaps and out-of-order frames.
`unchanged_reads` counts polls with no fresh frame. Missing measurements appear as JSON `null`.
The latest frame's sensor-to-return sample appears as `capture_latency_ms` when available.

Compare `--threads 1`, `--threads 2` and `--threads 3` on the same input and resolution with
the other RTDMS components running. Use the lowest thread count that sustains the required
throughput and latency. Each entry point caps OpenBLAS, OpenMP and OpenCV at one thread.
The ONNX Runtime intra-op pool follows `--threads` or `inference.yaml`. Check
`vcgencmd get_throttled` before and after the soak and record any nonzero mask with the run.

## Optional systemd service

Set the user, working directory and path to match the install. The user needs camera access.
The example writes JSONL under the component directory and sends console status to journald.

```ini
[Unit]
Description=RTDMS eating recognition

[Service]
User=rtdms
WorkingDirectory=/opt/rtdms/models/eating
ExecStart=/opt/rtdms/models/eating/.venv/bin/python scripts/run_pi.py --headless --log runs/service.jsonl
Restart=on-failure

[Install]
WantedBy=multi-user.target
```
