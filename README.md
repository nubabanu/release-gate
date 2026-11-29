# release-gate

[![ci](https://github.com/zuhalsicim/release-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/zuhalsicim/release-gate/actions/workflows/ci.yml)

A small web app that answers one question for a model release:

**May this candidate replace the current release, and if not, why?**

On the real results of [sql-under-compression](https://github.com/zuhalsicim/sql-under-compression) it says hold for the 4-bit q4_k_m: it answers 33 fewer of 1,034 Spider questions than f16 (59 lost, 26 gained, p = 0.00045), more than the 1-point policy allows, although it is 2.6 times as fast. q8_0 ships. q5_k_m gets "cannot tell": no loss is shown, but a 1-point loss could hide in that run.
The paired numbers are in [`data/`](data/), the tests in [`tests/`](tests/) check them against the benchmark, and CI starts the Docker image on every push and asks it for the q4_k_m decision.

To reproduce: `docker compose up --build`, then open <http://localhost:8000>; `pytest` runs the statistics, gate and API tests. Details under [How to run it](#how-to-run-it).

It reads benchmark result files, compares a candidate with the current release question by question, applies a release policy, and answers "ship", "hold" or "cannot tell" with its reasons in plain sentences. It keeps a release history with promote and rollback.

The data is real. It comes from [sql-under-compression](https://github.com/zuhalsicim/sql-under-compression), a benchmark of one language model (Qwen2.5-Coder-1.5B-Instruct) at four precisions: `f16`, `q8_0`, `q5_k_m` and `q4_k_m`. That benchmark measures the model. This app turns the measurements into a release decision. See [`data/PROVENANCE.md`](data/PROVENANCE.md).

## The three decisions

Each candidate passes three checks against the current release: accuracy, speed and memory. The overall decision is the worst of the three ("hold" before "cannot tell" before "ship").

The accuracy check is the one that needs care. The benchmark asked all 1034 questions of the Spider development set to every precision. For each question we know whether the current release and the candidate answered it correctly. Only the questions where they differ say anything about a difference: "lost" (current right, candidate wrong) and "gained" (the reverse). The exact two-sided sign test says how likely a split this uneven would be if both versions were equally good.

- **hold**: the test shows a loss (p below the significance level), and the loss is larger than the policy allows.
- **cannot tell**: no loss is shown, but the run could not have shown a loss of the allowed size either. With the number of questions that differ, the smallest net loss the test would call significant is larger than the allowed loss. A loss of the allowed size could hide in this run.
- **ship**: everything else. Either no loss is shown and the run was fine enough to show one of the allowed size, or a loss is shown that stays within the allowance, or so few questions differ that even losing all of them would stay within the allowance.

Speed and memory are single measurements without an interval, so they only give "ship" or "hold".

### The real example

Current release `f16`. Policy: at most 1 point of accuracy loss, at least 1.2 times the speed, at most 4 GB of peak memory, significance level 0.05.

| Candidate | Correct of 1034 | Lost / gained | p | Smallest net loss the run could see | Decision |
|---|---|---|---|---|---|
| q8_0 | 646 | 6 / 5 | 1.000 | 9 questions (0.9 points) | **ship** |
| q5_k_m | 653 | 14 / 20 | 0.392 | 14 questions (1.4 points) | **cannot tell** |
| q4_k_m | 614 | 59 / 26 | 0.00045 | 21 questions (2.0 points) | **hold** |

(`f16` itself answered 647 correctly.)

- **q4_k_m: hold.** It answers 33 fewer questions correctly (3.2 points). Fair coin tosses split 59 to 26 or more unevenly with p = 0.00045. The loss is shown, and it is more than the 1 point allowed. It is 2.6 times as fast as f16; the gate still holds it.
- **q8_0: ship.** No loss is shown (6 lost, 5 gained). With 11 differing questions, a net loss of 9 questions (0.9 points) would already have been significant. A loss larger than 1 point would have shown, and it did not.
- **q5_k_m: cannot tell.** No loss is shown either; it even gained more than it lost. But with 34 differing questions, the test needs a net loss of 14 questions (1.4 points) before it can call a loss significant. A loss of 1 point could hide in this run. Under a 1.5-point policy the gate says "ship".

This is the point of the three-way answer: "no loss seen" is not the same as "no loss". The benchmark's own history shows why. A first run with 200 questions saw no significant loss for q4_k_m at all; the run with 1034 questions shows 3.2 points.

## How to run it

With Docker:

```
docker compose up --build
```

Then open <http://localhost:8000>. The release history is kept in a Docker volume.

Without Docker (Python 3.12 and Node 24):

```
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt        # on Windows: .venv\Scripts\pip
cd frontend && npm ci && npm run build && cd ..
.venv/bin/uvicorn --factory release_gate.api:create_app --port 8000
```

The API serves the built frontend from `frontend/dist`. For frontend work, run the API as above and `npm run dev` in `frontend/`; Vite forwards `/api` to port 8000.

Settings, all optional: `RELEASE_GATE_DATA` (folder with the result files, default `data/`), `RELEASE_GATE_STATE` (the release history file, default `state/releases.json`), `RELEASE_GATE_STATIC` (the built frontend, default `frontend/dist`). The first release is `f16`.

## The API

| Route | What it does |
|---|---|
| `GET /api/candidates` | Every variant: file size, peak memory, tokens per second, correct / total, accuracy with its Wilson 95 % interval. |
| `GET /api/compare?baseline=&candidate=&level=0.05` | The paired comparison: lost, gained, sign test p, the smallest net loss the run could have seen at `level`, and every lost question with both SQL answers. |
| `POST /api/gate` | Body: `candidate`, optional `baseline` (default: the current release) and `policy` (`max_accuracy_loss_points`, `min_speedup`, `max_peak_memory_gb`, `significance_level`). Answer: the decision, one reason per check. |
| `GET /api/releases` | The current release, the previous one, and the whole history, newest first. |
| `POST /api/releases/promote` | Body: `variant`, `policy`, optional `override_reason`. Runs the gate against the current release. Refuses (409) anything but "ship" without an override reason; records the decision, the reasons and the override. |
| `POST /api/releases/rollback` | Returns to the previous release; refuses (409) if there is none. |
| `GET /healthz` | Liveness, the number of variants and the current release. |
| `GET /metrics` | Request count and total latency per method, route and status, in the Prometheus text format. |

Errors answer with `{"detail": "..."}` in plain words: 404 for an unknown variant, 400 for the same variant twice, 409 for a refused promotion or rollback, 422 for a malformed policy or query. Every request writes one JSON line to standard output.

## What is tested

Run `pytest` and, in `frontend/`, `npm test`, `npm run typecheck` and `npm run lint`. GitHub Actions runs all of it on every push, plus `ruff`, and builds the Docker image, starts it and asks it for a gate decision.

- **Statistics** (`tests/test_stats.py`): 59 lost and 26 gained give p = 0.00045; equal counts give 1; zero differing questions give 1 and "nothing can be seen"; the smallest detectable split equals the benchmark's README for 11, 34 and 85 differing questions; for every count from 6 to 119 the returned split is exactly the border of significance.
- **Gate** (`tests/test_gate.py`): every branch of the decision on made-up variants.
- **API** (`tests/test_api.py`): every route with the real data, including every error answer. The served numbers equal the benchmark's README table (647, 646, 653 and 614 of 1034; lost / gained 6 / 5, 14 / 20, 59 / 26; file size, memory and speed as rounded there). Promote with and without override, rollback, history after a restart, metrics and the log line.
- **Frontend** (Vitest and Testing Library): the decision badge for all three outcomes, the promote flow with and without override (including an empty reason and the keyboard), the lost-questions view, and the whole page against a fake API.

Not tested: the page in a real browser by an automated test, screen readers, several processes writing the same history file, load.

## Limits

- **One model, one dataset.** Four precisions of one small model on the 1034 questions of the Spider development set. The gate's logic is general; these numbers are not.
- **The data is a copy.** The files in `data/` are copies of another repository's result files. Size, memory and speed come from a 200-question run on one shared 2-CPU machine; accuracy from a run with all 1034 questions. See [`data/PROVENANCE.md`](data/PROVENANCE.md) and the benchmark's own limits.
- **The gate compares the observed loss with the allowance.** It is not a formal non-inferiority test: a shown loss of 0.8 points under a 1-point policy is "ship", although the true loss could be somewhat larger. "Smallest net loss the run could see" takes the number of differing questions as observed.
- **Speed and memory have no interval.** They are one measurement each; the gate treats them as exact.
- **A JSON file is the store.** One process, one file, a lock and an atomic replace. Not for several instances.
- **No authentication.** Anyone who can reach the app can promote and roll back. The history records the gate decision and the override reason, not a person.

## Files

| File | What it does |
|---|---|
| `release_gate/stats.py` | Wilson interval, exact sign test, smallest split and net loss the test can see. |
| `release_gate/data.py` | Reads the result files and checks that they agree with themselves. |
| `release_gate/compare.py` | Pairs two variants question by question. |
| `release_gate/gate.py` | The policy and the three decisions, with their reasons. |
| `release_gate/releases.py` | The release history in a JSON file. |
| `release_gate/observability.py` | Metrics and the request log line. |
| `release_gate/api.py` | The routes, error answers and the static frontend. |
| `frontend/src/types.ts`, `frontend/src/api.ts` | The types of every API answer and the typed client. |
| `frontend/src/App.tsx`, `frontend/src/components/` | The page. |
| `scripts/copy_data.py` | Copies the result files from the benchmark repository again. |

## Licence

MIT, see [`LICENSE`](LICENSE). The result files in `data/` come from [sql-under-compression](https://github.com/zuhalsicim/sql-under-compression), also MIT.
