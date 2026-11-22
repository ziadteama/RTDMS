from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from rtdms_eating.config import ConfigError, load_inference_config
from rtdms_eating.inference.temporal_filter import FilterParams, TemporalFilter

NORMAL = (0.95, 0.03, 0.02)
EATING = (0.05, 0.9, 0.05)
DRINKING = (0.05, 0.05, 0.9)


def test_normal_and_single_spike() -> None:
    filt = TemporalFilter()
    times = (0.0, 0.16, 0.34, 0.53, 0.62, 0.83, 1.24)
    outputs = [filt.update(t, EATING if t == 0.53 else NORMAL) for t in times]
    assert [o.state for o in outputs] == ["UNCERTAIN"] * 2 + ["NORMAL"] * 5
    assert [o.transition.t for o in outputs if o.transition] == [0.34]
    assert outputs[-1].state_since == 0.34


@pytest.mark.parametrize("fps", [5, 30])
def test_entry_uses_seconds(fps: int) -> None:
    filt = TemporalFilter(FilterParams(ema_tau_s=0, warmup_s=0))
    # Alternate slightly shorter and longer steps around the nominal sample rate.
    times = [(i + (0.1 if i % 2 else 0)) / fps for i in range(2 * fps)]
    outputs = [filt.update(t, EATING) for t in times]
    (entry,) = [o.transition for o in outputs if o.state == "EATING" and o.transition]
    assert 0.6 <= entry.t <= 0.6 + 1.1 / fps


def test_ema_uses_elapsed_time() -> None:
    filt = TemporalFilter(FilterParams(ema_tau_s=0.4, warmup_s=0))
    first = filt.update(0, NORMAL)
    assert first.smoothed == NORMAL
    assert filt.update(0.13, None).smoothed == NORMAL
    result = filt.update(0.4, EATING)
    assert result.smoothed[1] == pytest.approx(0.9 + (0.03 - 0.9) / 2.71828182846)


def test_hysteresis_exit_dwell_and_flicker() -> None:
    filt = TemporalFilter(FilterParams(ema_tau_s=0, warmup_s=0))
    for t in (0, 0.22, 0.61):
        output = filt.update(t, EATING)
    assert output.state == "EATING"
    for t, probs in (
        (0.79, (0.4, 0.5, 0.1)),
        (0.98, DRINKING),
        (1.21, EATING),
        (1.44, DRINKING),
        (1.76, EATING),
        (1.99, NORMAL),
        (2.37, NORMAL),
        (2.76, NORMAL),
    ):
        output = filt.update(t, probs)
        assert output.state == "EATING"
        assert output.transition is None
        assert output.confidence == probs[1]
    output = filt.update(2.81, NORMAL)
    assert output.transition is not None
    assert (output.transition.from_state, output.state) == ("EATING", "NORMAL")


def test_direct_switch_waits_for_switch_dwell() -> None:
    filt = TemporalFilter(FilterParams(ema_tau_s=0, warmup_s=0, min_off_s=1.3))
    for t in (0, 0.22, 0.61):
        filt.update(t, EATING)
    for t in (0.87, 1.24, 1.63):
        assert filt.update(t, DRINKING).state == "EATING"
    output = filt.update(1.7, DRINKING)
    assert output.transition is not None
    assert (output.transition.from_state, output.transition.to_state) == ("EATING", "DRINKING")
    assert output.transition.confidence == 0.9


def test_stale_quality_and_reset() -> None:
    filt = TemporalFilter(FilterParams(ema_tau_s=0, min_on_s=0))
    assert filt.update(0, EATING).state == "UNCERTAIN"
    assert filt.update(0.32, EATING).state == "EATING"
    rejected = filt.update(0.63, DRINKING, quality_ok=False)
    assert rejected.smoothed == EATING
    assert rejected.state == "EATING"
    stale = filt.update(0.84, None)
    assert stale.state == "UNCERTAIN"
    assert stale.confidence == 0.9
    assert filt.update(0.92, EATING).state == "EATING"
    reset = filt.update(3.07, NORMAL)
    assert reset.state == "UNCERTAIN"
    assert reset.smoothed == NORMAL
    assert filt.update(3.25, NORMAL).transition is None
    assert filt.update(3.4, NORMAL).state == "NORMAL"


def test_low_probability_mask_and_timestamp_validation() -> None:
    filt = TemporalFilter(FilterParams(ema_tau_s=0, min_on_s=0, warmup_s=0))
    assert filt.update(0.05, EATING).state == "EATING"
    output = filt.update(0.19, (0.34, 0.33, 0.33))
    assert (output.state, output.confidence, output.state_since) == ("UNCERTAIN", 0.34, 0.19)
    for t in (0.19, 0.12, float("nan")):
        with pytest.raises(ValueError, match="strictly increasing"):
            filt.update(t, NORMAL)
    assert filt.update(0.24, (0.4, 0.5, 0.1)).state == "EATING"


def test_disabled_eating_folds_into_normal_without_changing_ema() -> None:
    filt = TemporalFilter(FilterParams(enabled_activities=("DRINKING",)))
    for tick in range(12):
        output = filt.update(tick / 10, EATING)
        assert output.smoothed == EATING
        assert output.state == ("UNCERTAIN" if tick < 3 else "NORMAL")
    assert output.confidence == pytest.approx(0.95)


def test_drinking_only_sequence_preserves_states_and_timing() -> None:
    both = TemporalFilter()
    drinking_only = TemporalFilter(FilterParams(enabled_activities=("DRINKING",)))
    for tick, probs in enumerate([(1, 0, 0)] * 10 + [(0.1, 0, 0.9)] * 20 + [(1, 0, 0)] * 20):
        assert both.update(tick / 10, probs) == drinking_only.update(tick / 10, probs)


def test_disabled_eating_mixed_evidence() -> None:
    filt = TemporalFilter(
        FilterParams(
            enabled_activities=("DRINKING",),
            ema_tau_s=0,
            warmup_s=0,
            min_on_s=0,
            min_off_s=0,
            enter={"EATING": 0.6, "DRINKING": 0.4},
        )
    )
    assert filt.update(0, (0.25, 0.3, 0.45)).state == "NORMAL"  # Folded NORMAL wins.
    assert filt.update(0.1, (0.34, 0.33, 0.33)).state == "UNCERTAIN"  # Raw max gates.
    assert filt.update(0.2, DRINKING).state == "DRINKING"
    assert filt.update(0.3, EATING).state == "NORMAL"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("enter", {"EATING": 0.35, "DRINKING": 0.6}),
        ("min_on_s", -0.1),
        ("uncertain_max_p", 1.1),
        ("enabled_activities", ["DRINKING", "DRINKING"]),
        ("enabled_activities", ["NORMAL"]),
        ("enabled_activities", "DRINKING"),
    ],
)
def test_temporal_yaml_validation(tmp_path: Path, key: str, value: object) -> None:
    config = Path(__file__).resolve().parents[1] / "configs" / "inference.yaml"
    assert load_inference_config(config).temporal == replace(
        FilterParams(), enabled_activities=("DRINKING",), ema_tau_s=0.3, min_on_s=0.4
    )
    data = yaml.safe_load(config.read_text(encoding="utf-8"))
    data["temporal"][key] = value
    path = tmp_path / "inference.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"\.temporal"):
        load_inference_config(path)
