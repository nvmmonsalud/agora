# Offline evaluation diagnostics

Inspect completed evaluation artifacts without model calls:

```sh
./.venv/bin/python -m scripts.evaluate diagnose \
  --plan /private/study/plan.json \
  --results /private/study/results.json \
  --review /private/study/review.json \
  --acceptance /private/study/acceptance.json \
  --output /private/study/diagnostics.json
```

Review and acceptance are optional; acceptance requires its matching review.
Omitted judgments are reported as unknown. Synthetic fixtures require the explicit
`--allow-synthetic` flag and remain labeled synthetic. Stopped, incomplete,
unknown-usage, malformed or mismatched artifacts are refused.

The command reads only the named JSON inputs. It never discovers credentials,
opens a study directory or application database, constructs a provider client,
or runs inference. Each input is bounded to 32 MiB. Output is created exclusively
with mode 0600; an existing path is never overwritten. Input artifacts are unchanged.
Exit 0 means diagnostics were created, including when historical acceptance failed.
Exit 2 means the command or artifacts were refused; it does not imply answer quality.

The sealed metadata report separates all, selected and nonselected calls; exact
forbidden-token echoes; source and round-one peer exposure; and mechanical citation
observations under the captured policy. It copies validated review aggregates and
historical acceptance failure metadata when supplied. Raw answers, sources,
requests, tokens, citation strings and review rationale are excluded.

Exact matches miss paraphrases. Peer exposure does not establish causation;
citation resolution does not establish support or coverage. Artifact hashes and
review validation do not independently prove provider execution or reviewer truth.
This command creates no semantic scores and changes no historical gates or verdicts.

See the [implementation contract](milestones/2026-10-25-offline-evaluation-diagnostics.md)
and [verification report](reviews/2026-10-25-offline-evaluation-diagnostics.md).
