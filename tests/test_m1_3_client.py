"""Execute shipped inline UI voting behavior at the approved browser seam."""
import pytest
from tests.test_m1_2_client import ui_script, _assert_scenario, requires_node


@requires_node
@pytest.mark.parametrize('scenario', [
    'ballot_eligible_template_buttons', 'ballot_empty_is_none',
    'ballot_unverified_no_controls', 'human_vote_old_session_cannot_mutate_new',
    'ballot_rejections_visible', 'ballot_missing_replay_visible',
])
def test_ballot_ui_behaviors(ui_script, scenario):
    _assert_scenario(scenario, ui_script)
