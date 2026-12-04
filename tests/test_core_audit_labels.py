import re
from pathlib import Path

import pytest

from src.core.fsm import Action
from src.core.labels import AUDIT_ACTION_LABELS

SRC = Path(__file__).resolve().parents[1] / "src"
WRITTEN = re.compile(r"""action=["']((?:case|cover|handover|datachange|account)\.[a-z_]+)["']""")
RECORDED = {m for f in SRC.rglob("*.py") for m in WRITTEN.findall(f.read_text(encoding="utf-8"))}


@pytest.mark.parametrize("action", sorted(RECORDED | {"case.plan", "handover.save"} | {f"case.{a.value}" for a in Action}))
def test_every_recorded_action_has_a_name_in_the_audit_page(action):
    assert action in AUDIT_ACTION_LABELS
