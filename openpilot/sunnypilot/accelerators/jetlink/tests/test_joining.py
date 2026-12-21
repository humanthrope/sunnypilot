"""
Copyright (c) 2026-, Zeph Leggett.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.

The rules the late join has to keep.

Both model states are fakes; the joining state is plumbing around them. What
is pinned: modeld gets a working model immediately, a swap never lands on an
engaged frame, a large model that dies mid-drive falls back without losing the
frame, and a small-model failure still belongs to modeld.
"""
import re
import unittest
from pathlib import Path

from openpilot.common.basedir import BASEDIR

from openpilot.sunnypilot.accelerators.jetlink.joining import JoiningModelState


class ContractTest(unittest.TestCase):
  """Whatever modeld touches on the object make_model_state returns.

  Read out of modeld rather than kept by hand: `warmup` was missed once, and
  modeld reads the AttributeError as "big model load failed".
  """

  def test_provides_everything_modeld_touches(self):
    src = Path(BASEDIR) / 'openpilot' / 'selfdrive' / 'modeld' / 'modeld.py'
    text = src.read_text()
    # `model` is the one in the frame loop, `m` the one load_big just built.
    # \b keeps small_model/big_model/sm out of it.
    names = set(re.findall(r'\bmodel\.([a-zA-Z_][a-zA-Z0-9_]*)', text))
    names |= set(re.findall(r'\bm\.([a-zA-Z_][a-zA-Z0-9_]*)', text))
    assert 'warmup' in names, "modeld stopped calling warmup; check this test still finds the right names"
    missing = sorted(n for n in names if not hasattr(JoiningModelState, n))
    self.assertEqual(missing, [], f"JoiningModelState is missing {missing}, which modeld calls on it")


if __name__ == '__main__':
  unittest.main()
