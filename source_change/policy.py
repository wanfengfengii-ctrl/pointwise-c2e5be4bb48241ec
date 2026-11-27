"""Shared source-change policy for library and touring desks."""

from recordings.samples import SampleWindow
from service import conflict


def intervals_overlap(left: SampleWindow, right: SampleWindow) -> bool:
    """Return whether two half-open windows have a non-empty intersection."""
    return left.start < right.end and right.start < left.end


def window_contains(outer: SampleWindow, inner: SampleWindow) -> bool:
    return outer.start <= inner.start and inner.end <= outer.end


def map_contained_window(source_window: SampleWindow,
                         replacement_window: SampleWindow,
                         original_window: SampleWindow) -> SampleWindow:
    """Map a window fully contained in the withdrawn source window.

    Equal offsets are used in the replacement recording.  Callers are
    responsible for checking containment and equal source samples.
    """
    if not window_contains(source_window, original_window):
        raise conflict('replacement_does_not_cover_whole_ticket')
    offset = original_window.start - source_window.start
    start = replacement_window.start + offset
    end = start + original_window.length
    return SampleWindow(start, end)
