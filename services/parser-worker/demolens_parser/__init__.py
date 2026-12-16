"""DemoLens parser worker.

Layering (spec §5.4, §5.7): this package only *extracts and computes data*.
It never renders video or reconstructs a 3D replay.

- extract.py   : the only module that talks to demoparser2
- schema.py    : normalized, parser-independent data model
- metrics.py   : pure metric functions (documented in docs/METRICS.md)
- highlights.py: pure rule-based highlight detection
- pipeline.py  : file -> provenance + match data + stats + highlights
- benchmark.py : accuracy against human-labeled ground truth
"""

PARSER_VERSION = "0.1.1"
OUTPUT_SCHEMA_VERSION = "1"
