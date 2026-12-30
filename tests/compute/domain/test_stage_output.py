"""What stage 1 keeps writes and reads its own bytes, exactly."""

from __future__ import annotations

import numpy as np
import pytest

from capex_engine.compute.domain.requests import View
from capex_engine.compute.domain.stage_output import Stage1Output
from capex_engine.compute.domain.window import SpendWindow


def output() -> Stage1Output:
    rng = np.random.default_rng(7)
    windows = {
        (View.PER_PERIOD, 0): SpendWindow(3, rng.random(5)),
        (View.CUMULATIVE, 0): SpendWindow(0, rng.random(1)),
        (View.CUMULATIVE, 1): SpendWindow(12, rng.random(40)),
    }
    means = {key: rng.random(2) * 1e3 for key in windows}
    return Stage1Output(np.array([1.0, 50.0]), windows, means)


def test_it_reads_back_exactly_what_it_wrote() -> None:
    kept = output()
    shape, data = kept.to_plain()
    assert shape == (len(data) // 8,)
    back = Stage1Output.from_plain(shape, data)
    assert back.quantities.tolist() == kept.quantities.tolist()
    assert list(back.windows) == list(kept.windows)
    for key, window in kept.windows.items():
        assert back.windows[key].start == window.start
        assert back.windows[key].probabilities.tolist() == window.probabilities.tolist()
        assert back.means[key].tolist() == kept.means[key].tolist()


def test_it_reads_a_result_with_no_windows() -> None:
    empty = Stage1Output(np.array([2.0]), {}, {})
    back = Stage1Output.from_plain(*empty.to_plain())
    assert back.windows == {} and back.quantities.tolist() == [2.0]


def test_bytes_that_do_not_match_their_shape_are_refused() -> None:
    shape, data = output().to_plain()
    with pytest.raises(ValueError, match="shape"):
        Stage1Output.from_plain((shape[0] + 1,), data)
    with pytest.raises(ValueError, match="shape"):
        Stage1Output.from_plain((shape[0] - 1,), data[:-8])


def test_it_splits_into_one_output_for_each_view_and_period_end() -> None:
    kept = output()
    items = list(kept.items())
    assert [(view, k) for view, k, _ in items] == list(kept.windows)
    for view, k, item in items:
        assert list(item.windows) == [(view, k)] == list(item.means)
        assert item.quantities.tolist() == kept.quantities.tolist()
        back = Stage1Output.from_plain(*item.to_plain())
        assert back.windows[view, k].start == kept.windows[view, k].start
        assert back.windows[view, k].probabilities.tolist() == (
            kept.windows[view, k].probabilities.tolist()
        )
        assert back.means[view, k].tolist() == kept.means[view, k].tolist()


def test_an_output_with_no_windows_has_no_items() -> None:
    assert list(Stage1Output(np.array([2.0]), {}, {}).items()) == []
