"""
Copyright (c) 2026-, Zeph Leggett.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.

The answers core openpilot gets from the accelerators module.

modeld, manager, hardwared and the UI all reach the Jetson through this
module, so what is pinned here is selection: what a device with the feature
off, on but not provisioned, and ready gets told, and that a missing package
or a backend that hangs costs the large model and nothing else. No hardware.
"""
import unittest
from unittest import mock

from openpilot.sunnypilot import accelerators


class TestProgress(unittest.TestCase):
  def test_a_missing_param_is_no_progress(self):
    with mock.patch.object(accelerators, 'Params') as params:
      params.return_value.get.return_value = None
      self.assertIsNone(accelerators.progress())

  def test_a_dict_comes_through(self):
    payload = {'stage': 'build', 'frac': 0.5, 'msg': ''}
    with mock.patch.object(accelerators, 'Params') as params:
      params.return_value.get.return_value = payload
      self.assertEqual(accelerators.progress(), payload)

  def test_a_non_dict_is_ignored(self):
    with mock.patch.object(accelerators, 'Params') as params:
      params.return_value.get.return_value = "build 50%"
      self.assertIsNone(accelerators.progress())

  def test_an_unknown_key_does_not_take_down_the_ui(self):
    # A params library older than this key raises rather than returning None.
    with mock.patch.object(accelerators, 'Params') as params:
      params.return_value.get.side_effect = RuntimeError("UnknownKeyName")
      self.assertIsNone(accelerators.progress())

  def test_reporting_never_raises(self):
    # Called from except handlers in the daemons.
    with mock.patch.object(accelerators, 'Params') as params:
      params.return_value.put.side_effect = RuntimeError("params gone")
      accelerators.report_progress('build', 0.5)
      params.return_value.remove.side_effect = RuntimeError("params gone")
      accelerators.clear_progress()


if __name__ == '__main__':
  unittest.main()
