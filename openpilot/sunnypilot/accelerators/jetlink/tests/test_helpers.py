"""
Copyright (c) 2026-, Zeph Leggett.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openpilot.sunnypilot.accelerators.jetlink import helpers


class TestGadgetStatus(unittest.TestCase):
  """The gadget is set up at boot, by root, from launch_chffrplus.sh. This file
  is the only way the reason for a failure reaches anything a user can see."""

  def setUp(self):
    self.tmp = tempfile.mkdtemp()
    self.status = Path(self.tmp) / 'jetlink-gadget'
    patcher = mock.patch.object(helpers, 'GADGET_STATUS', self.status)
    self.addCleanup(patcher.stop)
    patcher.start()

  def test_missing_file_is_not_an_error(self):
    # A build that never ran the setup at all reads the same as not installed.
    assert helpers.gadget_error() is None

  def test_ok_is_not_an_error(self):
    self.status.write_text('ok\n')
    assert helpers.gadget_error() is None

  def test_empty_is_not_an_error(self):
    self.status.write_text('')
    assert helpers.gadget_error() is None

  def test_reason_is_unwrapped(self):
    self.status.write_text('error: kernel has no USB gadget support\n')
    assert helpers.gadget_error() == 'kernel has no USB gadget support'

  def test_bare_reason_survives(self):
    self.status.write_text('something went wrong')
    assert helpers.gadget_error() == 'something went wrong'

  def test_unreadable_status_is_not_an_error(self):
    # Path.exists() and read_text() raise rather than return on a root-only
    # path; an availability check must never take a process down over one.
    with mock.patch.object(Path, 'read_text', side_effect=PermissionError):
      assert helpers.gadget_error() is None


class TestGadgetAlert(unittest.TestCase):
  """Only complain to someone who asked for the link. With it off, a device
  that cannot present the gadget should simply not offer the feature."""

  def alert_with(self, enabled: bool, reason: str | None):
    with mock.patch.object(helpers, 'enabled', return_value=enabled), \
         mock.patch.object(helpers, 'gadget_error', return_value=reason):
      return helpers.gadget_alert()

  def test_silent_when_off(self):
    assert self.alert_with(False, 'kernel has no USB gadget support') is None

  def test_speaks_up_when_switched_on(self):
    assert self.alert_with(True, 'kernel has no USB gadget support') == 'kernel has no USB gadget support'

  def test_nothing_to_say_when_healthy(self):
    assert self.alert_with(True, None) is None


if __name__ == '__main__':
  unittest.main()
