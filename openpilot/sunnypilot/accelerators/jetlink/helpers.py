"""
Copyright (c) 2026-, Zeph Leggett.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.

Where the model is, whether the Jetson is attached, and how far along it is.

Models come from models.json and comma's LFS, not the model manager: every
bundle it offers is a tinygrad pkl for a GPU the Jetson does not have.
"""
from __future__ import annotations

import time
from pathlib import Path

from openpilot.common.params import Params
from openpilot.common.swaglog import cloudlog

# none of these are CLEAR_ON_MANAGER_START: readiness must survive a reboot or
# every ignition rebuilds a 160 s engine
P_ENABLED = "JetlinkEnabled"        # user toggle; only True enables
P_ENDPOINT = "JetlinkEndpoint"      # optional "host:port" to use TCP instead of USB


def _get(key: str, default=None):
  """Read a param, tolerating a params library that predates the key.

  Called from hardwared and the UI's param thread, so UnknownKeyName here
  would take down a process that has nothing to do with jetlink.
  """
  try:
    return Params().get(key)
  except Exception:
    return default


def link_endpoint() -> tuple[str, int] | None:
  """A host:port override, for running the Jetson over ethernet during bring-up."""
  raw = _get(P_ENDPOINT)
  if not raw:
    return None
  host, _, port = raw.strip().partition(':')
  return host, int(port or 5599)


# the comma is the USB gadget and the Jetson the host, decided by the kernels:
# AGNOS has CONFIG_USB_F_FS built in, L4T images are often stripped of the
# gadget modules. See jetlink/docs/transport.md
GADGET_PATH = Path("/sys/kernel/config/usb_gadget/jetlink")
FFS_MOUNT = Path("/dev/ffs-jetlink")
UDC_PATH = Path("/sys/class/udc")
# written by scripts/setup_gadget.sh at boot: "ok", or "error: <reason>"
GADGET_STATUS = Path("/dev/shm/jetlink-gadget")


def gadget_error() -> str | None:
  """Why the USB gadget is unavailable, if it is.

  The gadget is set up at boot by root from launch_chffrplus.sh, nowhere a
  user would look. A missing file is not an error: the setup never ran.
  """
  try:
    reason = GADGET_STATUS.read_text().strip()
  except OSError:
    return None
  if not reason or reason == 'ok':
    return None
  return reason.removeprefix('error:').strip() or None


def gadget_bound() -> bool:
  """Has our gadget been attached to a device controller?"""
  try:
    return bool((GADGET_PATH / "UDC").read_text().strip())
  except OSError:
    return False


def host_attached() -> bool:
  """Has a host (the Jetson) enumerated and configured us?"""
  try:
    udc = (GADGET_PATH / "UDC").read_text().strip()
  except OSError:
    return False
  if not udc:
    return False
  try:
    return (UDC_PATH / udc / "state").read_text().strip() == "configured"
  except OSError:
    return False


def link_configured() -> bool:
  """Can we even attempt a link? The gadget exists, or TCP is configured.

  Not host_attached(): the UDC only binds when something opens ep0, and nothing
  opens ep0 unless the link looks usable. Waiting for a host deadlocks.
  """
  if gadget_error() is not None:
    return False
  if link_endpoint() is not None:
    return True
  try:
    return (FFS_MOUNT / "ep0").exists()
  except OSError:
    # a root-only mount raises PermissionError from stat; unusable either way
    return False


# a USB3 link recovery passes through "addressed" for a moment, and presence
# read at 2 Hz should not blink for it
PRESENCE_HOLD = 5.0
_last_configured = 0.0


def gadget_present() -> bool:
  """Is a Jetson actually on the other end right now?

  True once something holds the gadget open and a host has configured us,
  held for PRESENCE_HOLD after that stops.
  """
  global _last_configured
  if link_endpoint() is not None:
    return True
  now = time.monotonic()
  if host_attached():
    _last_configured = now
    return True
  return now - _last_configured < PRESENCE_HOLD


def connect(deadline: float | None = None):
  """Open the link. USB unless an endpoint override is set.

  `deadline` is per frame and defaults to FRAME_TIMEOUT: modeld blocks on a
  frame the way it blocks on a chestnut.
  """
  from jetlink.client import FRAME_TIMEOUT, JetlinkClient
  deadline = FRAME_TIMEOUT if deadline is None else deadline
  endpoint = link_endpoint()
  if endpoint is not None:
    host, port = endpoint
    cloudlog.warning("jetlink: connecting over tcp to %s:%d", host, port)
    return JetlinkClient.open_tcp(host, port, deadline=deadline)
  # the comma is the gadget and the Jetson the host; see gadget_present()
  return JetlinkClient.open_ffs(str(FFS_MOUNT), gadget=str(GADGET_PATH), deadline=deadline)


def enabled() -> bool:
  """Has the user switched the link on? JetlinkEnabled == True and nothing else.

  Not "absent means auto": the gadget comes up at boot with the package
  installed, so auto turned installation into enablement.
  """
  return bool(_get(P_ENABLED))


def gadget_alert() -> str | None:
  """The gadget failure worth an alert: only for someone who asked for the link."""
  return gadget_error() if enabled() else None
