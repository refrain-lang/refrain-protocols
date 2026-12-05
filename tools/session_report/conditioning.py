"""The recorder's engine-input conditioning, applied to recorded EEG before a replay.

The recorder never feeds the engine raw amplifier samples. It high-passes them
causally at 0.5 Hz (4th-order Butterworth, primed at the first sample, so a DC
offset starts settled rather than as a step) and notches the mains frequency
(``iirnotch``, Q 30). raw.xdf keeps the samples from before that, so a replay that
wants to see what the engine saw has to apply it again. Without it a recording
that carries a large DC offset (BrainBit Flex: tens of thousands of uV) is read
by an envelope as signal.

``condition`` is the one implementation; tools/guard_replay.py and session_report
both use it.
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy import signal as sg

HIGHPASS_HZ = 0.5
HIGHPASS_ORDER = 4
NOTCH_Q = 30.0
DEFAULT_MAINS_HZ = 60.0


def condition(x: np.ndarray, fs: float, mains: float) -> np.ndarray:
    """The host's engine-input conditioning: causal 0.5 Hz high-pass, mains notch."""
    sos = sg.butter(HIGHPASS_ORDER, HIGHPASS_HZ / (fs / 2), "high", output="sos")
    y, _ = sg.sosfilt(sos, x, zi=sg.sosfilt_zi(sos) * x[0])
    b, a = sg.iirnotch(mains, NOTCH_Q, fs)
    y, _ = sg.lfilter(b, a, y, zi=sg.lfilter_zi(b, a) * y[0])
    return y


def condition_chunks(chunks: Sequence[np.ndarray], fs: float, mains: float) -> list[np.ndarray]:
    """``condition`` each channel of the concatenated chunks; return them split as recorded.

    The filters run over the whole recording in one pass, as they ran live, and the
    result is cut back on the original chunk boundaries (zero-sample chunks included),
    so chunk timing and the events placed between chunks are unchanged.
    """
    if not 0 < mains < fs / 2:
        raise ValueError(f"mains notch at {mains:g} Hz is not below the Nyquist frequency "
                         f"of a {fs:g} Hz recording")
    if not chunks:
        return []
    lengths = [len(c) for c in chunks]
    data = np.concatenate([np.asarray(c, dtype=float) for c in chunks])
    if len(data) == 0:
        return [np.asarray(c, dtype=float) for c in chunks]
    if data.ndim == 1:
        out = condition(data, fs, mains)
    else:
        out = np.column_stack([condition(data[:, j], fs, mains) for j in range(data.shape[1])])
    return np.split(out, np.cumsum(lengths)[:-1])
