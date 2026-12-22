"""Road dash cam clips, rendered after the drive from CARLA's recorder log.

Filming the road live costs the driving loop two extra cameras plus JPEG encoding all the time.
Instead the recorder logs every actor each tick (cheap), a crash only marks the moment, and when
the drive ends each moment is replayed with front and rear cameras on the hero car:
`crash_<date>-<time>_front.avi` / `_rear.avi`, stamped like a dash cam (time, speed, GPS).
"""

from __future__ import annotations

import io
import math
import queue
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import carla
import pygame

from .dashcam import gps_text, stamp, write_avi
from .drive import DASHCAMS
from .world_extras import geolocation, set_weather


@dataclass(frozen=True, slots=True)
class Moment:
    t: float  # seconds since the recording started (simulation time)
    label: str  # crash / manual
    when: datetime  # wall-clock time of the moment: file name and stamp


def render_clips(
    client: carla.Client,
    log_path: Path,
    moments: list[Moment],
    folder: Path,
    weather: str | None = None,
    pre_s: float = 15.0,
    post_s: float = 5.0,
    fps: float = 15.0,
    progress: Callable[[int, int], None] | None = None,
) -> list[Path]:
    """Replays each moment and writes one clip per dash cam. The live actors must be gone."""
    world = client.get_world()
    world_map = world.get_map()
    original = world.get_settings()
    s = world.get_settings()
    s.synchronous_mode, s.fixed_delta_seconds = True, 1.0 / fps
    world.apply_settings(s)
    if weather:
        set_weather(world, weather)
    folder.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    try:
        for i, m in enumerate(moments):
            if progress is not None:
                progress(i + 1, len(moments))
            written += _render_one(
                client, world, world_map, log_path, m, folder, pre_s, post_s, fps
            )
    finally:
        client.stop_replayer(False)
        world.apply_settings(original)
    return written


def _render_one(
    client: carla.Client,
    world: carla.World,
    world_map: carla.Map,
    log_path: Path,
    m: Moment,
    folder: Path,
    pre_s: float,
    post_s: float,
    fps: float,
) -> list[Path]:
    start = max(0.0, m.t - pre_s)
    duration = m.t - start + post_s
    client.replay_file(str(log_path), start, duration, 0, False)
    for _ in range(2):  # the replayer spawns its actors
        world.tick()
    hero = next(
        (
            a
            for a in world.get_actors().filter("vehicle.*")
            if a.attributes.get("role_name") == "hero"
        ),
        None,
    )
    if hero is None:
        print(f"dash cam: no hero car in the replay at {m.t:.1f} s")
        client.stop_replayer(False)
        return []
    lib = world.get_blueprint_library()
    cams: dict[str, tuple[carla.Sensor, queue.Queue[carla.Image]]] = {}
    for name, (mount, (w, h), fov) in DASHCAMS.items():
        bp = lib.find("sensor.camera.rgb")
        bp.set_attribute("image_size_x", str(w))
        bp.set_attribute("image_size_y", str(h))
        bp.set_attribute("fov", str(fov))
        cam = world.spawn_actor(bp, mount, attach_to=hero)
        q: queue.Queue[carla.Image] = queue.Queue()
        cam.listen(q.put)
        cams[name] = (cam, q)
    frames: dict[str, list[bytes]] = {name: [] for name in cams}
    last = hero.get_location()
    kmh = 0.0
    try:
        for k in range(int(duration * fps)):
            frame = world.tick()
            pygame.event.pump()  # the window stays responsive while this runs
            # A replayed car is moved, not driven: it reports no velocity, so speed comes from
            # how far it went since the last frame (smoothed: positions are interpolated).
            here = hero.get_location()
            step_kmh = math.hypot(here.x - last.x, here.y - last.y) * fps * 3.6
            kmh, last = (step_kmh if k == 0 else 0.7 * kmh + 0.3 * step_kmh), here
            lat, lon = geolocation(world_map, here)
            when = m.when + timedelta(seconds=start + k / fps - m.t)
            lines = (f"{kmh:3.0f} km/h", gps_text(lat, lon))
            for name, (_, q) in cams.items():
                img = _image_for(q, frame)
                if img is None:
                    continue
                surf = pygame.image.frombuffer(
                    bytearray(img.raw_data), (img.width, img.height), "BGRA"
                )
                stamp(surf, name, when, lines)
                buf = io.BytesIO()
                pygame.image.save(surf, buf, "frame.jpg")
                frames[name].append(buf.getvalue())
    finally:
        for cam, _ in cams.values():
            cam.stop()
            cam.destroy()
        client.stop_replayer(False)
    out = []
    for name, jpegs in frames.items():
        if len(jpegs) < 2:
            continue
        path = folder / f"{m.label}_{m.when:%Y%m%d-%H%M%S}_{name}.avi"
        write_avi(path, jpegs, fps, DASHCAMS[name][1])
        out.append(path)
    return out


def _image_for(q: queue.Queue[carla.Image], frame: int) -> carla.Image | None:
    try:
        while True:
            img = q.get(timeout=5.0)
            if img.frame >= frame:
                return img
    except queue.Empty:
        return None
