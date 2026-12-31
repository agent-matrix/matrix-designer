# Support brief export

Use matrix_designer.support.draft with a structured SupportBrief and the
LM-023 synthetic template. The original exporter still accepts ordinary
design bundles. The additional profile supports one project, the policy
citation and ticket summary, in an isolated tenant. It discards every
incoming approval and identifies unanswered decisions in the draft.

A design validation verdict is separate from project review. An operator
must obtain an independent review of the stamped design digest and an
approved solution revision before calling reviewed_export. Never build the
review object from a client submission. The exporter rebuilds the exact
draft, rejects unresolved choices and produces the original Builder inputs
plus a manifest and an acceptance-to-test mapping.

Run `python -m pytest -q tests/test_support_brief.py`. The paired CI job
uses the real LM-023 validator at 884bb3cf3bb82b691c457a929008521f3d0a9ee9.
The example approvals and data are synthetic. Export grants no database,
network, send, spending or execution permission. Remove the opt-in call
to return to ordinary design export.
