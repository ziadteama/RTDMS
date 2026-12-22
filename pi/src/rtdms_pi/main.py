"""Runtime entry point. Numeric thread limits precede all model imports."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from .config import RuntimeConfig
    from .runtime import Runtime

SHADOW_MODEL = "models/physiology/models/hr_shadow_mpddf_v1.json"


def build_runtime(
    config: RuntimeConfig,
    ble: bool,
    settings_provider: Callable[[], Mapping[str, Any]] | None = None,
) -> Runtime:
    from .buzzer import (
        BuzzerBackend,
        ConsoleBuzzer,
        GpioBuzzer,
        GpioVibration,
        PatternPlayer,
        SilentBuzzer,
    )
    from .clock import PhoneClock
    from .runtime import Runtime
    from .safety import Safety
    from .sources import (
        FrameSource,
        GarminPhysioSource,
        NullPhysioSource,
        PhysioSource,
        ScriptedFrameSource,
        StreamPipelineSource,
    )
    from .state import RuntimeState
    from .watch_alert import WatchAlert

    backend: BuzzerBackend
    if config.buzzer == "gpio":
        backend = GpioBuzzer(config.buzzer_pin)
    elif config.buzzer == "console":
        backend = ConsoleBuzzer()
    else:
        backend = SilentBuzzer()
    vibration = GpioVibration(config.vibration_pin) if config.vibration_pin is not None else None
    player = PatternPlayer(backend, vibration)
    phone_clock = PhoneClock(
        set_system_clock=(lambda t: time.clock_settime(time.CLOCK_REALTIME, t))
        if config.sync_system_clock
        else None,
    )
    state = RuntimeState(config.stale_s, config.physio_stale_s, phone_clock=phone_clock)
    source: FrameSource = (
        ScriptedFrameSource([]) if config.no_camera else StreamPipelineSource(config)
    )
    physio: PhysioSource = (
        GarminPhysioSource(config.physio_stale_s)
        if config.physiology or ble
        else NullPhysioSource()
    )
    return Runtime(
        source,
        physio,
        player,
        state,
        tick_rate=config.tick_rate,
        settings_provider=settings_provider,
        safety=Safety(config.repo_root / SHADOW_MODEL),
        watch_alert=WatchAlert(),
    )


def main() -> None:
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    from .config import RuntimeConfig
    from .health import HealthProbe
    from .http_debug import DebugServer
    from .incidents.clip import Mp4Transcoder
    from .incidents.frames import ClipRecorder
    from .incidents.http_server import serve as serve_incidents
    from .incidents.ring import Entry, FrameRing
    from .incidents.sink import RingIncidentSink
    from .incidents.store import IncidentStore
    from .incidents_api import ClockedIncidentSink
    from .ownership import Ownership
    from .pair_controls import PairControls
    from .payloads import alert_payload, status_payload
    from .settings import SettingsStore
    from .sources import StreamPipelineSource

    config = RuntimeConfig.from_args()
    ble = (
        config.ble
        if config.ble is not None
        else (not config.no_camera and importlib.util.find_spec("bless") is not None)
    )
    ble = ble or config.fake_ble
    settings_store = SettingsStore(config.state_dir / "settings.json")
    runtime = build_runtime(config, ble, settings_provider=settings_store.read)

    store = IncidentStore(config.state_dir / "incidents")
    ring = FrameRing(seconds=27.0, fps=10.0)  # status and alert rows; frames are in `recorder`
    recorder = ClipRecorder(fps=config.clip_fps)
    transcoder = Mp4Transcoder()
    sink = RingIncidentSink(ring=ring, store=store, transcoder=transcoder, frames=recorder)

    owner = Ownership(config.state_dir, retire=sink.retire)
    if isinstance(runtime.frame_source, StreamPipelineSource):
        runtime.frame_source.owner = owner
        runtime.frame_source.clip = recorder
    transcoder.recover(store.root)  # after ownership has hidden anything it must
    controls = None

    orig_start = runtime.frame_source.start
    last_ring_push = 0.0

    def start_with_ring(on_frame: Any) -> None:
        def on_frame_wrapper(frame: Any) -> None:
            on_frame(frame)
            nonlocal last_ring_push
            now = time.monotonic()
            if now - last_ring_push >= 0.1:  # <= 10 fps
                last_ring_push = now
                s = runtime.state.snapshot()
                ring.push(
                    Entry(
                        t_mono=now,
                        t_wall=time.time(),
                        jpeg=None,
                        status=status_payload(s),
                        alert=alert_payload(s.decision, s.t, runtime.state.phone_clock),
                    )
                )

        orig_start(on_frame_wrapper)

    runtime.frame_source.start = start_with_ring  # type: ignore[method-assign]

    debug_server: DebugServer | None = None
    incident_server = None
    try:
        health_probe = HealthProbe(
            state=runtime.state,
            settings_provider=settings_store.read,
            physio_source=runtime.physio_source,
            config=config,
            state_dir=config.state_dir,
            extra_diag=runtime.diagnostics,
        )
        controls = PairControls(owner, config.pairing_pin, health_probe)
        debug_server = DebugServer(
            runtime.state,
            runtime.player,
            config,
            owner,
            settings_provider=settings_store.read,
            health_probe=health_probe,
        )
        debug_server.start()
        incident_server = serve_incidents(
            config.host,
            config.incident_port,
            store,
            ClockedIncidentSink(sink, runtime.state.phone_clock),
            owner,
        )
        if ble:
            from .ble.server import run_runtime_ble

            asyncio.run(
                run_runtime_ble(
                    config, runtime, incidents=sink, settings=settings_store, owner=owner
                )
            )
        else:
            runtime.run_forever()
    finally:
        if controls:
            controls.close()
        if incident_server:
            incident_server.stop()
        if debug_server:
            debug_server.stop()
        runtime.stop()
        recorder.close()


if __name__ == "__main__":
    main()
