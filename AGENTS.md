# Working on this repository

How to set it up, run the checks and make a change. Why each tool and setting is
there: [DECISIONS.md](DECISIONS.md).

## Set up, test, lint

```bash
python -m venv .venv && . .venv/bin/activate         # Python 3.12
pip install -r requirements-dev.txt
pip install pre-commit==4.7.0 && pre-commit install  # hooks run before every commit
pytest -q                                            # statistics, gate and API
coverage run -m pytest -q && coverage report         # with coverage, as in CI
(cd frontend && npm ci && npm run typecheck && npm run lint && npm test)
pre-commit run --all-files                           # every hook, as CI runs them
```

`docker compose up --build` starts the whole app on <http://localhost:8000>; `python -m release_gate` starts it without Docker, after `npm run build` in `frontend/`.

## Layout

- `release_gate/`: the FastAPI service: `api.py`, the decision in `gate.py`, the statistics in `stats.py`, the release history in `releases.py`, logs and request ids in `observability.py`, the start in `__main__.py`.
- `data/`: copies of sql-under-compression's result files, made by `scripts/copy_data.py`; `data/PROVENANCE.md` says where they come from.
- `frontend/`: the React page, which the API serves from `frontend/dist`.
- `tests/`: the tests. `Dockerfile` and `docker-compose.yml`: the image and how to start it. The release history goes to `state/`, which is not committed.

## Rules for every change

- Every number in the README comes from the files in `data/`, and the tests check them against the benchmark; never type a number by hand.
- Result files are written by the code. Never edit one by hand; run the code again.
- No dead code: no unused functions, arguments, settings or commented-out code.
- Comments say why, not what: no section banners, no emoji, no docstrings that repeat the signature, no marketing words.
- A new dependency, tool, limit or threshold gets a short entry in DECISIONS.md: why, and which alternative was rejected.
- A change in how the app fails (a new error, status code or log line) updates the table under "Failure modes" in the README.
- Commits are authored as `Zuhal Karadavut <94466074+zuhalsicim@users.noreply.github.com>`; a message says what changed and why, with no trailers.
