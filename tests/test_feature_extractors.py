"""Tests for the public feature-extraction entry points.

``jetson_edge_ai_security.features.extractors`` is the stable import surface
for window extraction: it re-exports ``SlidingWindowExtractor``,
``build_feature_window`` and ``window_stream`` from the ``windows`` module.
These tests pin that surface (names, identity with the implementation) and
check the behaviour a caller gets through it: window cadence, the aggregate
fields of each ``FeatureWindow``, and argument validation. Events are built in
memory with fixed timestamps, so every test is deterministic and fast.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from jetson_edge_ai_security.features import extractors, windows
from jetson_edge_ai_security.features.extractors import (
    SlidingWindowExtractor,
    build_feature_window,
    window_stream,
)
from jetson_edge_ai_security.schemas import FeatureWindow, TelemetryEvent

START = datetime(2026, 1, 1, tzinfo=UTC)


def _events(count: int, *, seconds_apart: float = 1.0) -> list[TelemetryEvent]:
    """Return ``count`` synthetic events with predictable field values."""
    return [
        TelemetryEvent(
            timestamp=START + timedelta(seconds=index * seconds_apart),
            source_ip=f"198.18.0.{index % 4}",
            dest_ip=f"198.18.1.{index % 2}",
            protocol="TCP" if index % 2 else "UDP",
            packet_size=100 + index,
            tcp_flags="S" if index % 3 == 0 else None,
            attack_label=index % 5 == 0,
        )
        for index in range(count)
    ]


def test_public_names_match_all() -> None:
    assert sorted(extractors.__all__) == [
        "SlidingWindowExtractor",
        "build_feature_window",
        "window_stream",
    ]
    for name in extractors.__all__:
        assert hasattr(extractors, name)


def test_reexports_are_the_windows_implementation() -> None:
    assert extractors.SlidingWindowExtractor is windows.SlidingWindowExtractor
    assert extractors.build_feature_window is windows.build_feature_window
    assert extractors.window_stream is windows.window_stream


def test_build_feature_window_aggregates() -> None:
    events = _events(6)

    window = build_feature_window(events)

    assert isinstance(window, FeatureWindow)
    assert window.window_start == START
    assert window.window_end == START + timedelta(seconds=5)
    assert window.packet_count == 6
    assert window.mean_packet_size == pytest.approx(sum(range(100, 106)) / 6)
    assert window.max_packet_size == 105
    assert window.protocol_counts == {"UDP": 3, "TCP": 3}
    assert window.tcp_flag_counts == {"S": 2}
    assert window.attack_count == 2  # indices 0 and 5
    assert window.event_rate == pytest.approx(6 / 5.0)
    assert window.unique_source_ip_count == 4
    assert window.unique_dest_ip_count == 2
    assert window.metadata == {"window_size": 6}


def test_build_feature_window_is_order_independent_for_bounds() -> None:
    events = _events(4)

    forward = build_feature_window(events)
    backward = build_feature_window(list(reversed(events)))

    assert backward.window_start == forward.window_start
    assert backward.window_end == forward.window_end
    assert backward.packet_count == forward.packet_count


def test_build_feature_window_single_event_uses_minimum_duration() -> None:
    event = TelemetryEvent(timestamp=START, packet_size=None)

    window = build_feature_window([event])

    assert window.packet_count == 1
    assert window.mean_packet_size == 0
    assert window.max_packet_size == 0
    assert window.unique_source_ip_count == 0
    assert window.event_rate == pytest.approx(1 / 1e-6)


def test_build_feature_window_rejects_empty_input() -> None:
    with pytest.raises(ValueError, match="no events"):
        build_feature_window([])


@pytest.mark.parametrize(
    ("count", "window_size", "step", "expected"),
    [
        (10, 4, 1, 7),
        (10, 4, 2, 4),
        (10, 4, 3, 3),
        (3, 4, 1, 0),
        (4, 4, 10, 0),
    ],
)
def test_sliding_window_count(count: int, window_size: int, step: int, expected: int) -> None:
    extractor = SlidingWindowExtractor(window_size=window_size, step=step)

    result = list(extractor.windows(_events(count)))

    assert len(result) == expected
    assert all(window.packet_count == window_size for window in result)


def test_sliding_window_advances_by_step() -> None:
    result = list(SlidingWindowExtractor(window_size=3, step=2).windows(_events(9)))

    starts = [window.window_start for window in result]
    assert starts == [START + timedelta(seconds=s) for s in (0, 2, 4, 6)]


def test_window_stream_matches_extractor() -> None:
    events = _events(12)

    via_stream = list(window_stream(events, window_size=5, step=3))
    via_class = list(SlidingWindowExtractor(window_size=5, step=3).windows(events))

    assert via_stream == via_class


def test_window_stream_accepts_a_generator() -> None:
    result = list(window_stream(iter(_events(6)), window_size=2, step=2))

    assert len(result) == 3


@pytest.mark.parametrize(("window_size", "step"), [(0, 1), (-1, 1), (1, 0), (1, -2)])
def test_extractor_rejects_invalid_arguments(window_size: int, step: int) -> None:
    with pytest.raises(ValueError):
        SlidingWindowExtractor(window_size=window_size, step=step)
