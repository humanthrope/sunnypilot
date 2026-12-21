"""
Copyright (c) 2026-, Zeph Leggett.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.
"""

# ui_state's accelerator view beside upstream's chestnut state, and the tici
# models panel's link toggle and accelerator picker.

import os
import signal
from contextlib import ExitStack
from unittest import mock

from openpilot.common.test import OpenpilotTestCase

os.environ["BIG"] = "0"
os.environ.setdefault("SCALE", "1")


_window = ExitStack()


def setUpModule():
  """Hidden raylib window + isolated params dir for the module. Widgets need textures, so a window is required."""
  import raylib_nb as rl
  from openpilot.common.prefix import OpenpilotPrefix

  _window.enter_context(OpenpilotPrefix())
  # init_window's SIGINT/SIGTERM handlers only request a close. Left in the
  # runner's worker, a process it forks later survives terminate(), and the
  # worker's exit waits on it for good
  for sig in (signal.SIGINT, signal.SIGTERM):
    previous = signal.getsignal(sig)
    if previous is not None:
      _window.callback(signal.signal, sig, previous)
  rl.set_config_flags(rl.ConfigFlags.FLAG_WINDOW_HIDDEN)
  from openpilot.system.ui.lib.application import gui_app
  gui_app.init_window("test_accelerator_ui", fps=30)
  _window.callback(gui_app.close)


def tearDownModule():
  _window.close()


def params():
  from openpilot.common.params import Params
  from openpilot.selfdrive.ui.ui_state import ui_state

  p = Params()
  ui_state.params = p
  ui_state.update_params()
  return p


def accelerator(present=False, ready=False, progress=None, stock=False, choices=None):
  stack = ExitStack()
  for name, value in (("present", present), ("ready", ready), ("progress", progress),
                      ("uses_stock_runner", stock), ("model_choices", choices or []),
                      ("unavailable_reason", None)):
    stack.enter_context(mock.patch(f"openpilot.sunnypilot.accelerators.{name}", return_value=value))
  return stack


class FakeSM:
  def __init__(self, board, big=False, alive=False, recv=0, state='none'):
    self.board = board
    self.recv_frame = {"modelV2": recv}
    self.alive = {"modelV2": alive}
    self.big = big
    self.state = state

  def __getitem__(self, name):
    if name == "deviceState":
      return type("DS", (), {"chestnutPresent": self.board})()
    if name == "modelDataV2SP":
      return type("SP", (), {"acceleratorState": self.state})()
    assert name == "modelV2"
    return type("M", (), {"big": self.big})()


class TestUIStateAcceleratorView(OpenpilotTestCase):
  @staticmethod
  def _with(sm, started=False):
    from openpilot.selfdrive.ui.ui_state import ui_state
    saved = ui_state.sm, ui_state.started, ui_state._started_frame, ui_state.accelerator_view, ui_state.chestnut_present
    ui_state.sm, ui_state.started, ui_state._started_frame = sm, started, 0
    ui_state.chestnut_present = sm.board
    return saved

  @staticmethod
  def _restore(saved):
    from openpilot.selfdrive.ui.ui_state import ui_state
    ui_state.sm, ui_state.started, ui_state._started_frame, ui_state.accelerator_view, ui_state.chestnut_present = saved

  def test_a_fitted_chestnut_never_asks_the_accelerator(self, params):
    """A board present is upstream's path byte for byte: no view, and nothing in the
    state update consults sunnypilot/accelerators."""
    from openpilot.selfdrive.ui.ui_state import ui_state, ChestnutState
    saved = self._with(FakeSM(board=True))
    try:
      with accelerator(present=True, ready=True, stock=True):
        ui_state.update_params()
      assert ui_state.accelerator_view is None
      ui_state.chestnut_compiled = True
      with mock.patch("openpilot.sunnypilot.accelerators.present", side_effect=AssertionError("consulted")), \
           mock.patch("openpilot.sunnypilot.accelerators.ready", side_effect=AssertionError("consulted")):
        ui_state._update_chestnut_state()
      assert ui_state.chestnut_state == ChestnutState.READY
    finally:
      self._restore(saved)

  def test_no_board_and_nothing_of_ours_is_no_view(self, params):
    from openpilot.selfdrive.ui.ui_state import ui_state, ChestnutState
    saved = self._with(FakeSM(board=False))
    try:
      with accelerator():
        ui_state.update_params()
      assert ui_state.accelerator_view is None
      ui_state._update_chestnut_state()
      assert ui_state.chestnut_state == ChestnutState.DISCONNECTED
    finally:
      self._restore(saved)

  def test_an_attached_accelerator_builds_the_view(self, params):
    from openpilot.selfdrive.ui.ui_state import ui_state, ChestnutState
    saved = self._with(FakeSM(board=False))
    try:
      with accelerator(present=True, ready=True, stock=True):
        ui_state.update_params()
      view = ui_state.accelerator_view
      assert view is not None and view.present and view.ready and view.uses_stock_runner
      ui_state._update_chestnut_state()
      assert ui_state.chestnut_state == ChestnutState.READY
    finally:
      self._restore(saved)

  def test_a_bundle_that_is_not_running_does_not_read_compiled(self, params):
    """Under the accelerator override manager runs stock modeld, so a stored tinygrad
    bundle must not make the icon say the big model is ready."""
    from openpilot.selfdrive.ui.ui_state import ui_state
    from openpilot.sunnypilot.models.helpers import ACTIVE_BUNDLE_KEYS
    saved = self._with(FakeSM(board=False))
    compiled, real = ui_state.chestnut_compiled, ui_state.params
    # served from a wrapper rather than written: the model manager's validation
    # discards a bundle it cannot resolve, from whatever thread reaches it first
    fake = mock.Mock(wraps=real)
    fake.get.side_effect = lambda key, *a, **k: {"runner": "tinygrad"} if key == ACTIVE_BUNDLE_KEYS["qcom"] else real.get(key, *a, **k)
    try:
      ui_state.chestnut_compiled = False
      ui_state.params = fake
      with accelerator(present=True, stock=True):
        ui_state.update_params()
      assert ui_state.model_runner_tinygrad
      assert ui_state.chestnut_compiled is False
      with accelerator(present=True, stock=False):
        ui_state.update_params()
      assert ui_state.chestnut_compiled is True
    finally:
      ui_state.params = real
      ui_state.chestnut_compiled = compiled
      self._restore(saved)

  def test_onroad_disconnected_then_active(self, params):
    from openpilot.selfdrive.ui.ui_state import ui_state, ChestnutState
    saved = self._with(FakeSM(board=False, alive=True, recv=1, state='retrying'), started=True)
    try:
      with accelerator(present=False, ready=True, stock=True):
        ui_state.update_params()
      assert ui_state.accelerator_view is not None
      ui_state._update_chestnut_state()
      assert ui_state.chestnut_state == ChestnutState.DISCONNECTED

      with mock.patch.object(ui_state, 'sm', FakeSM(board=False, big=True, alive=True, recv=1, state='running')):
        with accelerator(present=True, ready=True, stock=True):
          ui_state.update_params()
        ui_state._update_chestnut_state()
      assert ui_state.chestnut_state == ChestnutState.ACTIVE
    finally:
      self._restore(saved)

  def test_the_status_name_is_read_where_sm_updates(self, params):
    from openpilot.selfdrive.ui.sunnypilot.ui_state import UIStateSP
    from openpilot.selfdrive.ui.ui_state import ui_state
    saved = self._with(FakeSM(board=False, state='joining'))
    try:
      UIStateSP.update(ui_state)
      with accelerator(present=True):
        ui_state.update_params()
      view = ui_state.accelerator_view
      assert view is not None and view.state == 'joining'
    finally:
      self._restore(saved)
