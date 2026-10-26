"""Configuration failures must block a handoff before any model work is started."""
from pathlib import Path
import shutil

import pytest

from scripts.check_agents import GUIDANCE, check


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def setup_copy(tmp_path):
    # Only public configuration/docs are needed; no app, provider or DB is copied.
    for directory in ('.codex', 'docs', 'agora', 'evaluation', 'scripts', 'tests'):
        for source in (ROOT / directory).rglob('*'):
            if source.is_file() and source.suffix in ('.md', '.toml', '.py', '.json', '.js', '.css'):
                if '__pycache__' not in source.parts:
                    target = tmp_path / source.relative_to(ROOT)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
    for filename in ('AGENTS.md', 'CLAUDE.md', 'PRODUCT.md', 'DESIGN.md'):
        shutil.copyfile(ROOT / filename, tmp_path / filename)
    return tmp_path


def test_current_setup_is_structurally_valid():
    assert check(ROOT) == []


@pytest.mark.parametrize('failure', ['missing_role', 'invalid_toml', 'missing_reading', 'broken_link', 'disabled_agents'])
def test_invalid_setup_is_refused(setup_copy, failure):
    root = setup_copy
    agent = root / '.codex/agents/agora_protocol.toml'
    if failure == 'missing_role':
        agent.unlink()
    elif failure == 'invalid_toml':
        agent.write_text('name = [')
    elif failure == 'missing_reading':
        agent.write_text(agent.read_text().replace('docs/STATUS.md', 'omitted-status'))
    elif failure == 'broken_link':
        (root / 'docs/STATUS.md').write_text('[contract](missing-contract.md)')
    else:
        path = root / '.codex/config.toml'
        path.write_text(path.read_text().replace('enabled = true', 'enabled = false'))
    assert check(root), f'{failure} must block configuration acceptance'
