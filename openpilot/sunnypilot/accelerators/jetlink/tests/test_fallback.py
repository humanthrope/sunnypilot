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


def buffer():
  return Tensor.zeros(4, 8, device='CPU').contiguous().realize()


def small_model():
  """The parts of modeld's ModelState that the reset touches. Its input_queues
  also hold the per-frame inputs, which every run overwrites."""
  return SimpleNamespace(state_pairs={k: f'next_{k}' for k in STATE},
                         input_queues={k: buffer() for k in (*STATE, 'traffic_convention')},
                         outputs={f'next_{k}': buffer() for k in STATE},
                         prev_desire=np.ones(8), npy={'desire': np.ones(8)})


def run(model):
  """What ModelState.run does to the state: its next_ output becomes the history the next run reads."""
  for k, next_k in model.state_pairs.items():
    model.outputs[next_k].assign(7).realize()
    model.input_queues[k], model.outputs[next_k] = model.outputs[next_k], model.input_queues[k]


class TestPrepareReset(OpenpilotTestCase):
  def test_reset_clears_the_history_the_next_run_reads(self):
    model = small_model()
    buffers = {id(t) for t in (*model.input_queues.values(), *model.outputs.values())}
    reset = prepare_reset(model)
    # the Jetson can fail after any number of small runs, so the history can be in either buffer of a pair
    for runs in (0, 1, 2, 3):
      for _ in range(runs):
        run(model)
      for t in model.input_queues.values():
        t.assign(7).realize()
      model.prev_desire.fill(1)
      model.npy['desire'].fill(1)
      reset()
      assert {id(t) for t in (*model.input_queues.values(), *model.outputs.values())} == buffers
      for k in STATE:
        np.testing.assert_array_equal(model.input_queues[k].numpy(), 0)
      np.testing.assert_array_equal(model.input_queues['traffic_convention'].numpy(), 7)
      np.testing.assert_array_equal(model.prev_desire, 0)
      np.testing.assert_array_equal(model.npy['desire'], 0)
