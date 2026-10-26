# Offline tools

Read root, `agora/AGENTS.md`, `docs/agents/reading-map.md` and the owning domain's
contract before edits. `evaluate.py` is an offline preparation/inspection/review
CLI: do not add live inference, credential discovery or automatic continuation.
Keep synthetic evidence explicitly labeled; preserve nonzero refusal/failure exits.
`check_agents.py` uses the standard library only and must not load credentials,
application modules, database state, provider SDKs or network clients. Configuration
checks validate structure/references, not instruction obedience or sandbox isolation.
