"""
Copyright (c) 2026-, Zeph Leggett.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.

The accelerator backend: everything core openpilot calls, and nothing else.

A module of functions behind sunnypilot.accelerators, the only thing core
openpilot imports. Anything only jetlinkd needs lives in helpers or spec_cache.
The `jetlink` client package can be absent on a device; this module imports
without it, and the functions that need it answer their negative default when
it is not there, logging once.
"""
from __future__ import annotations

from openpilot.sunnypilot.accelerators.jetlink import helpers, spec_cache


def enabled() -> bool:
  return helpers.enabled()


def present() -> bool:
  return helpers.gadget_present()


def ready() -> bool:
  # params only, no link IO: jetlinkd has already recorded the answer
  if not helpers.enabled() or helpers.gadget_error() is not None:
    return False
  spec = spec_cache.load()
  selected = helpers.selected_model()
  return (spec is not None and selected is not None and spec.sha256 == selected['oid']
          and helpers.engine_ready_for(spec.sha256))


def unavailable_reason() -> str | None:
  return helpers.gadget_alert()


def uses_stock_runner() -> bool:
  # the toggle alone. JetlinkModel defaults through selected_model(), so gating
  # on it left an enabled device on modeld_tinygrad where jetlink never runs.
  # Not presence or readiness: a late boot must not move manager mid-drive
  return helpers.enabled()


def model_choices() -> list[dict]:
  if not helpers.link_configured():
    return []
  selected = helpers.selected_model() or {}
  cached = helpers._get('JetlinkCachedModels') or []
  return [{'name': m['name'], 'selected': m['oid'] == selected.get('oid'),
           'cached': m['oid'] in cached} for m in helpers.model_index()]


def select_model(name: str) -> None:
  from openpilot.common.params import Params
  if name not in {m['name'] for m in helpers.model_index()}:
    raise ValueError(f'unknown jetlink model: {name}')
  Params().put(helpers.P_MODEL, name)
  Params().put_bool(helpers.P_ENABLED, True)
  Params().remove('ModelRunnerTypeCache')


def active_model_name() -> str | None:
  if not ready():
    return None
  return next((m['name'] for m in model_choices() if m['selected']), None)
