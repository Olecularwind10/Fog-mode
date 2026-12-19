# Backend rules

- Keep backend implementation and generated artifacts inside `backend/`.
- Deploy to AWS region `ap-south-1`; use stack name `fog-mode`.
- Lambda runtime is Python 3.12 on `x86_64`; do not introduce Docker.
- Keep `requirements.txt` comment-only. Lambda supplies `boto3`.
- `engine.py` must use only `math`, `heapq`, `re`, and `typing`; keep it pure
  Python with no I/O, network, wall-clock reads, or input-dictionary mutation.
- Keep station graph routing deterministic and allow an explicit fallback when
  no step-free path is available.
- Convert DynamoDB numeric values using shared `Decimal` conversion helpers;
  do not rely on implicit float serialization.
- Use DynamoDB `ConditionExpression` for deduplication and state transitions
  that must be atomic.
- The persisted decision enum is locked to
  `SENT | SUPPRESSED_HYSTERESIS | SUPPRESSED_COOLDOWN | NO_ACTION`.
- Keep secrets out of source control. Read credentials and tokens from
  environment variables or managed secret stores.
- Test engine behavior with `python -m unittest discover -s backend/tests -v`.
- Rebuild the deployment bundle with `python backend/prepare_bundle.py`.
