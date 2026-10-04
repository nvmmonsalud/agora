"""Canonical peer ballot validation and scoring; no database/provider side effects."""
MAX_RANKING_ITEMS = 32
MAX_MEMBER_ID_CHARS = 64
MAX_REASON_CHARS = 2000
ANSWER_EXCERPT_CHARS = 300


def normalize_ballot(payload, voter_id: str, candidate_ids: list[str]) -> dict:
    """Strict shape/bounds, stable de-duplication, no self/unknown nominations.

    The historical single-choice object is accepted explicitly; scalar rankings,
    coercions and conflicting single/ranked shapes are not.
    """
    if not isinstance(payload, dict) or set(payload) - {'ranking', 'voted_for', 'reason'}:
        raise ValueError('invalid ballot object')
    if 'ranking' in payload and 'voted_for' in payload:
        raise ValueError('ambiguous ballot shape')
    raw = payload.get('ranking')
    if 'ranking' not in payload and 'voted_for' in payload:
        raw = [payload['voted_for']]
    reason = payload.get('reason', '')
    if (not isinstance(raw, list) or len(raw) > MAX_RANKING_ITEMS
            or any(not isinstance(cid, str) or not 1 <= len(cid) <= MAX_MEMBER_ID_CHARS for cid in raw)
            or not isinstance(reason, str) or len(reason) > MAX_REASON_CHARS):
        raise ValueError('invalid ballot fields')
    allowed = set(candidate_ids)
    ranked = list(dict.fromkeys(cid for cid in raw if cid in allowed and cid != voter_id))
    return {'ranking': ranked, 'reason': reason.strip()}


def aggregate_rankings(rankings: dict, valid_ids: list[str]) -> dict:
    """N-p points for unique normalized ranks; human votes are never peer votes.

    Candidate order is canonical, unranked candidates score zero, empty/invalid
    ballots do not count as voters, and a first-choice tie has no leader.
    """
    candidates = list(dict.fromkeys(valid_ids))
    borda = {cid: 0 for cid in candidates}
    plurality = {cid: 0 for cid in candidates}
    matrix = {}
    for voter, raw in rankings.items():
        if voter not in candidates or voter == 'human':
            continue
        try:
            ranked = normalize_ballot({'ranking': raw}, voter, candidates)['ranking']
        except ValueError:
            continue
        if not ranked:
            continue
        matrix[voter] = ranked
        plurality[ranked[0]] += 1
        for position, cid in enumerate(ranked):
            borda[cid] += len(candidates) - position
    top = max(plurality.values(), default=0)
    leaders = [cid for cid, count in plurality.items() if count == top and count > 0]
    return {'plurality': {k: v for k, v in plurality.items() if v},
            'borda': {k: v for k, v in borda.items() if v}, 'matrix': matrix,
            'leader': leaders[0] if len(leaders) == 1 else None,
            'consensus': 'clear' if len(leaders) == 1 else 'split' if leaders else 'none',
            'n_voters': len(matrix)}
