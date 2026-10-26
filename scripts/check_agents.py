"""Check project agent configuration and reading paths without starting Codex or Agora."""
import argparse
import glob
import re
from pathlib import Path
import sys
import tomllib


ROLES = {
    'agora_protocol', 'agora_execution_controls', 'agora_evidence',
    'agora_grounding', 'agora_runtime_records', 'agora_ui',
    'agora_code_reviewer', 'agora_semantic_reviewer',
}
GUIDANCE = (
    'AGENTS.md', 'CLAUDE.md', 'agora/AGENTS.md', 'agora/static/AGENTS.md',
    'evaluation/AGENTS.md', 'scripts/AGENTS.md', 'tests/AGENTS.md',
    'tests/browser/AGENTS.md', 'docs/STATUS.md', 'docs/agents/workflow.md',
    'docs/agents/reading-map.md',
)
REQUIRED_READING = (
    'AGENTS.md', 'PRODUCT.md', 'docs/STATUS.md',
    'docs/agents/workflow.md', 'docs/agents/reading-map.md',
)


def check(root):
    """Return actionable structural errors, without importing application modules."""
    errors = []
    def require(condition, message):
        if not condition:
            errors.append(message)
    def read_toml(path):
        try:
            return tomllib.loads(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
            errors.append(f'{path.relative_to(root)}: {exc}')
            return {}

    config = read_toml(root / '.codex/config.toml')
    require(config.get('model') == 'gpt-6.1-sol', 'Coordinator model must be gpt-6.1-sol')
    settings = config.get('agents', {})
    if not isinstance(settings, dict):
        errors.append('agents must be a TOML table')
        settings = {}
    require(settings.get('enabled') is True, 'Project agents must be enabled')
    require(type(settings.get('max_concurrent_threads_per_session')) is int
            and settings['max_concurrent_threads_per_session'] == 2,
            'Project must cap concurrent subagents at two')
    paths = sorted((root / '.codex/agents').glob('*.toml'))
    require({p.stem for p in paths} == ROLES, 'Missing or unexpected project agent files')
    names = []
    allowed = {'name', 'description', 'model', 'model_reasoning_effort', 'developer_instructions'}
    for path in paths:
        agent = read_toml(path)
        name = agent.get('name')
        names.append(name)
        require(name == path.stem, f'{path.name}: name must match filename')
        require(set(agent) <= allowed, f'{path.name}: unexpected agent settings')
        for key in allowed:
            require(isinstance(agent.get(key), str) and bool(agent[key].strip()),
                    f'{path.name}: missing/non-string {key}')
        model = 'gpt-6.1-sol' if path.stem.endswith('reviewer') else 'gpt-6-luna'
        require(agent.get('model') == model, f'{path.name}: incorrect role model')
        require(agent.get('model_reasoning_effort') == 'high', f'{path.name}: effort must be high')
        instructions = agent.get('developer_instructions', '')
        if isinstance(instructions, str):
            for required in REQUIRED_READING:
                require(required in instructions, f'{path.name}: missing required reading {required}')
    require(len({str(n) for n in names}) == len(names), 'Duplicate agent names')

    for relative in GUIDANCE:
        path = root / relative
        try:
            text = path.read_text(encoding='utf-8')
        except (OSError, UnicodeError) as exc:
            errors.append(f'{relative}: {exc}')
            continue
        require(bool(text.strip()), f'{relative}: empty guidance')
        # Check local Markdown links and repository paths in inline code. Globbed
        # test routes must match at least one path. Historical private evidence is
        # never read; all these documents are the setup's public reading surface.
        for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', text):
            if '://' in target or target.startswith('#'):
                continue
            target = target.split('#', 1)[0]
            require((path.parent / target).exists(), f'{relative}: broken link {target}')
        for target in re.findall(r'`([^`\n]+)`', text):
            if not target.startswith(('docs/', 'agora/', 'tests/', 'evaluation/', 'scripts/', '.codex/')):
                continue
            if any(char.isspace() for char in target):
                continue
            require(bool(glob.glob(str(root / target))), f'{relative}: missing reading path {target}')

    for leaf in ('agora/static', 'tests/browser', 'evaluation', 'scripts'):
        chain = [root / 'AGENTS.md']
        parts = Path(leaf).parts
        chain += [root.joinpath(*parts[:i], 'AGENTS.md') for i in range(1, len(parts) + 1)]
        size = sum(p.stat().st_size for p in chain if p.exists())
        require(size < 32768, f'{leaf}: repository instruction chain exceeds default 32 KiB')
    reading_map = root / 'docs/agents/reading-map.md'
    if reading_map.exists():
        text = reading_map.read_text(encoding='utf-8')
        for role in ROLES:
            require(role in text, f'Reading map missing {role}')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = check(args.root.resolve())
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    print('Agent setup valid: 8 roles, project defaults, guidance paths and repository instruction sizes.')
    print('Structural check only: not model execution, instruction obedience, global guidance size or sandbox isolation.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
