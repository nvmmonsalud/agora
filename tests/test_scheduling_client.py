"""Execute shipped UI recovery for queue and deadline outcomes."""
import pytest
from tests.test_m1_2_client import ui_script, _assert_scenario, requires_node


@requires_node
@pytest.mark.parametrize("scenario", ["fg_queue_full_restores_controls", "fg_deadline_preserves_partial", "bg_ledger_footprint", "bg_legacy_ledger_unknown"])
def test_scheduling_ui_recovery(ui_script, scenario):
    _assert_scenario(scenario, ui_script)
