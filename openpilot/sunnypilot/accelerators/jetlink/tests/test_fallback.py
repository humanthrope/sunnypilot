"""
Copyright (c) 2026-, Zeph Leggett.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.
"""
from types import SimpleNamespace

import numpy as np
from tinygrad import Tensor

from openpilot.common.test import OpenpilotTestCase
from openpilot.sunnypilot.accelerators.jetlink.fallback import prepare_reset

STATE = ('state_img_q', 'state_desire_q', 'state_feat_q')


def small_model():
  """The parts of modeld's ModelState that the reset touches. Its input_queues
  also hold the per-frame inputs, which every run overwrites."""
  queues = {k: Tensor.zeros(4, 8, device='CPU').contiguous().realize() for k in (*STATE, 'traffic_convention')}
  return SimpleNamespace(state_pairs={k: f'next_{k}' for k in STATE}, input_queues=queues,
                         prev_desire=np.ones(8), npy={'desire': np.ones(8)})


class TestPrepareReset(OpenpilotTestCase):
  def test_reset_clears_history_in_place_on_repeated_fallbacks(self):
    model = small_model()
    identities = {k: id(v) for k, v in model.input_queues.items()}
    reset = prepare_reset(model)
    for _ in range(3):
      for q in model.input_queues.values():
        q.assign(7).realize()
      model.prev_desire.fill(1)
      model.npy['desire'].fill(1)
      reset()
      assert {k: id(v) for k, v in model.input_queues.items()} == identities
      for k in STATE:
        np.testing.assert_array_equal(model.input_queues[k].numpy(), 0)
      np.testing.assert_array_equal(model.input_queues['traffic_convention'].numpy(), 7)
      np.testing.assert_array_equal(model.prev_desire, 0)
      np.testing.assert_array_equal(model.npy['desire'], 0)
