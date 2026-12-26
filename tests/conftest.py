"""Test isolation: the API's durable paper state must never touch the
developer's real state file, and each test session starts fresh
(first-ever startup semantics)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_state_dir = Path(tempfile.mkdtemp(prefix="iwm-test-state-"))
os.environ["IWM_STATE_PATH"] = str(_state_dir / "paper-state.db")
