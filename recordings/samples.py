from dataclasses import dataclass

from service import invalid


@dataclass(frozen=True, slots=True)
class SampleWindow:
    start: int
    end: int

    def __post_init__(self):
        if type(self.start) is not int or type(self.end) is not int:
            raise invalid('invalid_window')
        if not 0 <= self.start < self.end:
            raise invalid('invalid_window')

    @property
    def length(self):
        return self.end - self.start

    def to_payload(self):
        return [self.start, self.end]


def normalize_samples(value):
    if not isinstance(value, list) or not value:
        raise invalid('invalid_samples')
    if any(type(sample) is not int for sample in value):
        raise invalid('invalid_samples')
    return tuple(value)


def validate_sample_window(value, sample_count=None):
    if not isinstance(value, list) or len(value) != 2:
        raise invalid('invalid_window')
    window = SampleWindow(*value)
    if sample_count is not None and window.end > sample_count:
        raise invalid('window_out_of_bounds', sample_count=sample_count)
    return window


def slice_samples(samples, window):
    if window.end > len(samples):
        raise invalid('window_out_of_bounds', sample_count=len(samples))
    return samples[window.start:window.end]
