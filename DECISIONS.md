# Decisions

Each entry: what was chosen, why, and what was rejected.

## Checks and CI

### pre-commit runs the checks

One file, `.pre-commit-config.yaml`, lists every check with a pinned version. The same hooks run locally before each commit and in CI on every push (job `pre-commit` in `.github/workflows/ci.yml`), so a check cannot pass in one place and fail in the other. Rejected: a Makefile or a script, which runs only when someone remembers it, and pre-commit.ci, which needs a GitHub App with write access to the repository.

### Basic file checks (pre-commit-hooks)

`check-yaml` and `check-toml` stop config files that would not parse, `check-merge-conflict` stops leftover conflict markers, `check-added-large-files` stops a file over 500 kB from being committed by accident, and two fixers remove trailing spaces and add the final newline, so diffs show only real changes. No hook touches `data/`: those files are written by code and must stay byte for byte as it wrote them.

### ruff check and ruff format

One fast tool for lint, import order and formatting. It used to run as a step of the test job with ruff 0.8.6; now it runs once, in the pre-commit job, and `requirements-dev.txt` pins the same version as the hook (0.17.6). Rejected: flake8, isort and black, three tools for what ruff does alone.

### Static analysis: mypy --strict, vulture, import-linter and deptry

`mypy --strict` (with `pydantic.mypy`) checks `release_gate`, `scripts` and `tests` in CI. `vulture` at 80 % confidence fails on dead functions or unused attributes, `import-linter` enforces the five-layer internal boundary (`__main__` -> `api` -> `gate`/`releases`/`observability` -> `compare` -> `data`/`stats`), and `deptry` verifies that every imported package is declared in `requirements.txt`. Rejected: leaving `tests/` untyped, where fixture mismatches hide until runtime, and manual code review alone for layer inversions.

### Tango paired score interval alongside the sign test

When few or zero questions differ (`lost + gained = 0` on a 5-question smoke test), comparing the raw differing share `(lost + gained) / total` against the policy allowance would ship a candidate on zero statistical evidence. `stats.paired_loss_interval` computes Tango's (1998) asymptotic score confidence interval for the paired binary difference `p_lost - p_gained`, and `gate.check_accuracy` requires its `(1 - significance_level)` upper bound to stay within `max_accuracy_loss_points` before the low-differing-count shortcut can ship. On 500 identical answers the upper bound is 0.8 points (`ship` under a 1-point policy); on 5 identical answers it is 43.4 points (`cannot tell`). Note that `smallest_detectable_net_loss` is the sign test's critical border (~50 % detection power at the border itself), not a high-power non-inferiority bound; `/api/compare` now exposes `loss_ci_low_points` and `loss_ci_high_points` directly alongside it.

### An additional exact non-inferiority decision

Ship, hold and cannot tell compare the observed loss, or the sign test's detection border, with the allowance. A separate function, `stats.paired_noninferiority`, answers a different question with two exact one-sided tests. Let the true accuracy loss be baseline minus candidate, and let the margin be `max_accuracy_loss_points / 100`. One test rejects "the loss is at least the margin" when the net loss (lost minus gained) is too small. The other rejects "the loss is at most the margin" when the net loss is too large. Each p-value is the exact unconditional tail of that net loss on the boundary. The discordant-pair probability is a nuisance parameter: the tail is maximised on a Clopper-Pearson interval of confidence `1 - gamma`, and `gamma` is then added (Berger and Boos, 1994; the paired form discussed by Sidik, 2003). `gamma` is `min(0.001, level / 2)`, so it is always smaller than the policy significance level. Binomial probabilities use the regularized incomplete beta function. The maximum on the interval is the largest value on a uniform grid of 65 points, refined by golden-section search on each run of local peaks.

The decision is non-inferior if the first p-value is below the level, inferior if the second is, and inconclusive if neither is. It is returned beside the original decision, in `non_inferiority` on `POST /api/gate` and in the command-line report, and it does not change ship, hold, cannot tell, the exit code, or promote and rollback. On the committed files under the 1-point policy the original decisions stay q4_k_m hold, q8_0 ship and q5_k_m cannot tell; the additional decisions are inferior, non-inferior and non-inferior. On a fixed table of 8 losses and no gains out of 8 questions, at a margin of 0, the upper tail is `(1/2)^8` and the reported p-value is that tail plus `0.001`.

This is still not a regulatory non-inferiority claim. The margin and the level are the release policy, not a pre-registered analysis; `gamma` and the 65-point grid are computational choices; and the sample is one model on one question set.

Rejected: replacing ship, hold and cannot tell with this decision; using only Tango's asymptotic interval, which does not keep a guaranteed level on small samples; and maximising the tail over every discordant rate from the margin up to 1 with no confidence restriction. That last rule stays exact, but at a 1-point margin it almost never decides, because a discordant rate near 1 is still inside the null.

### typos

Finds misspelled words in code, comments and the README. It knows a list of common misspellings and flags nothing else, so most names and units pass. It only reports: a German word or a name that looks like a misspelling would otherwise be "corrected" in place. Rejected: codespell, which does the same with a longer list of exceptions to keep.

### actionlint

Checks the workflow files before they are pushed: syntax, `${{ }}` expressions, the inputs of known actions, and every `run:` script through ShellCheck where ShellCheck is installed (as on GitHub's runners). Rejected: finding these errors only when a run fails.

### zizmor

Security checks for the workflows: actions not pinned to a commit, the checkout token left in the workspace, permissions wider than needed, values from outside pasted into shell commands. Rejected: reviewing workflows by eye only; zizmor knows the attacks that have hit real projects and runs on every change.

### gitleaks

Stops a commit that contains a key, a token or a password. Before a commit it reads what is staged; in CI, where nothing is staged, the step "No secret in any commit" reads the whole history (hence `fetch-depth: 0`). GitHub's secret scanning and push protection are on as well, but they act only when a commit reaches GitHub; gitleaks stops it before it leaves the machine. Rejected: the gitleaks GitHub Action, a second copy of the same tool with a version of its own to keep up to date.

### hadolint

Checks the Dockerfile: base images without a tag, a container that runs as root, shell-form commands, and the shell in `RUN` lines through ShellCheck. Two findings were fixed: the image runs as user 10001 instead of the name `app` (Kubernetes can check `runAsNonRoot` only for a numeric user), and the health check runs Python directly instead of through a shell. It comes from `hadolint-py`, which ships the hadolint binary as a Python package. Rejected: hadolint's own hook, which needs Docker or a system install.

### Coverage in the run summary

The tests run under coverage.py (`coverage run -m pytest`, with branch coverage), and `coverage report --format=markdown` writes the table into the run summary, so every run shows what the tests reach. Coverage counts the package `release_gate/`. The floor `fail_under = 95` in `pyproject.toml` fails the run when coverage drops: 97.3 % on 29 Nov 2026, rounded down to the multiple of 5 at least one point below, so that a small difference between Linux and Windows runs cannot fail it. Rejected: Codecov, a third-party app with a token; coverage comments on pull requests, which need a bot with write access; pytest-cov, a plugin for what one more command does.

### pip-audit

`.github/workflows/pip-audit.yml` installs the packages the way CI installs them for the tests and checks every installed package, the dependencies of the dependencies included, against the Python advisory database: on pull requests, on pushes to `main` and every Monday, because new advisories appear without any change here. Rejected: Dependabot alerts alone, which see only the packages named in the requirement files, and `pypa/gh-action-pip-audit`, a wrapper around the same tool whose last release is from August 2024.

### FastAPI 0.165, Starlette 1.10, pytest 9.2 and httpx2

The first pip-audit run failed on the pinned versions: seven advisories for Starlette 0.46.2, the last of them fixed in 1.3.1, and one for pytest 8.4.2, fixed in 9.0.3. FastAPI 0.115.14 had none of its own but accepts only Starlette below 0.47, so it moved too: FastAPI 0.165.0 with Starlette 1.10.0, and pytest 9.2.0 as in the other repositories. Starlette 1.x warns when its test client runs on httpx and asks for httpx2, so the tests now install httpx2 2.16.2 instead; the service itself makes no HTTP calls. All 91 Python tests and 16 frontend tests pass unchanged, with warnings turned into errors. Every new version was at least seven days old, as for Dependabot. Rejected: `pip-audit --ignore-vuln` for each advisory, which would keep a web framework with known holes in a service that ships as a Docker image.

### Actions pinned to commit SHAs

A tag such as `v7` can be moved to other code; a commit SHA cannot. The version stays as a comment, and Dependabot updates both. Every checkout sets `persist-credentials: false`, because no job pushes, and the token of every job may only read the repository (`contents: read`); only the CodeQL job may also write its findings (`security-events: write`). Rejected: tags, which trust the action's owner and everyone who can push to it.

### Dependabot

Once a week, one grouped pull request per ecosystem: GitHub Actions, the pre-commit hooks and pip (`requirements*.txt`) and npm (`frontend/`). A release is proposed only when it is seven days old, so a broken or hijacked release is usually withdrawn before it gets here. Its pull requests are never merged automatically. The served numbers come from the benchmark's committed files, not from a run with these packages, so a bump needs green CI, which checks them against the benchmark's README. Rejected: Renovate, which needs an app, and updating by hand, which does not happen.

### CodeQL

GitHub's code scanning for the Python code: injection, path traversal, unsafe deserialisation, weak cryptography. It runs on pushes to `main` and on pull requests, and its findings appear under Security > Code scanning. Rejected: Bandit, which looks at one statement at a time, while CodeQL follows a value from where it enters to where it is used.

### CONTRIBUTING.md

The contributor guide (setup, checks, layout, rules for every change) is `CONTRIBUTING.md`, the file GitHub links when someone opens an issue or a pull request. Rejected: rules spread over the README, where nobody looks for them before a change.

## Running it

### One JSON object per log line, with the standard library

Every line on standard output is one JSON object: the time in UTC, the level, the logger, the event, the request id when there is one, and the fields of that line. uvicorn's own lines and warnings from any other library go through the same formatter (`LOGGING_CONFIG` in `observability.py`). `create_app` sets this up first, so even a failed start is logged this way. What can still reach stderr as plain text is a Python `warnings` message and the traceback of a crash nobody caught. Rejected: structlog or python-json-logger, a dependency for about 30 lines; uvicorn's text format, which a machine can only read with a regular expression.

### A request id on every response and every line

Each request gets an id. It goes back in `X-Request-ID`, and a `ContextVar` attaches it to every line written while the request is handled, so no function has to pass it on. An id sent by a proxy or another service is kept if it is 1 to 128 letters, digits or `. _ : -`, the shapes of UUIDs and of the ids nginx and Envoy make; anything else is replaced, so a caller cannot put line breaks or long text into the log. Rejected: always a new id, which breaks the trail from one service to the next; any value the caller sends, which lets the caller write into the log.

### A plain ASGI middleware

`ObservabilityMiddleware` works on the ASGI messages directly. It adds the header to the message that starts the response, and when an exception arrives it knows whether a response has already begun, so it never sends a second one. It replaces `@app.middleware("http")`, which is Starlette's `BaseHTTPMiddleware`: that one copies every response through a stream between two tasks, and Starlette's documentation lists the problems this brings. results-api uses the same pattern.

### An unexpected error answers 500 with the request id

Before, an exception nobody expected came back as Starlette's plain text "Internal Server Error", and the page could only say "request failed with status 500". Now the answer is the usual `{"detail": ...}` and names the request id, and the ERROR line with the traceback carries the same id. Rejected: the traceback in the answer, which shows the code's insides to anyone who asks.

### `python -m release_gate` starts the server

`__main__.py` builds the app and hands it to `uvicorn.run`. A failed start (a missing result file, an unreadable history) is one JSON line and exit code 1, which Docker and Kubernetes understand. Started as `uvicorn --factory release_gate.api:create_app`, as before, the same failure was a Python traceback on stderr: uvicorn 0.32 catches only a `TypeError` from the factory. Rejected: the uvicorn command line with `--log-config`, which would make uvicorn's lines JSON but not the traceback.

### Localhost unless told otherwise

There is no login, so whoever reaches the port can promote and roll back. `python -m release_gate` listens on 127.0.0.1. The image sets `RELEASE_GATE_HOST=0.0.0.0`, because Docker's port mapping reaches the container from outside it, and `docker-compose.yml` publishes the port as `127.0.0.1:8000`, so the quick start is not on the network either. Rejected: 0.0.0.0 everywhere, which would put a laptop run on the network of whatever café it is in.

### Liveness and readiness are two endpoints

`/healthz` says the process answers. `/readyz` says a promotion would work now: the history can be read, its folder is writable, and the disk has room for the next write. That room is the history's size plus `WRITE_HEADROOM_BYTES` (64 KiB), because a write puts a complete new copy next to the old file before it replaces it. The largest event is under 7 KiB (an override reason of 500 emoji, which JSON writes as 12 bytes each); 64 KiB is nine of those. An orchestrator restarts a process that fails liveness and only stops sending traffic to one that fails readiness; a nearly full disk is no reason to restart. `/healthz` also reads the history, because it reports the current release (its answer is pinned by a test), so an unreadable history fails both. Rejected: one endpoint for both; a readiness check that writes a test file, which would write every few seconds forever.

### Docker's health check asks `/readyz`, every second while starting

Docker has one health check, and `docker compose up --wait` waits for it, so there "healthy" should mean ready, and `docker ps` shows a disk problem before a promotion fails. `--start-interval=1s` checks every second during the first 30 s, so `--wait` returns about a second after the app answers instead of after the 30 s interval. It needs Docker Engine 25 (January 2024) or newer. The cost: Swarm, or an autoheal container, replaces an unhealthy container, so there a nearly full disk would restart the app. This compose file has neither, and Kubernetes ignores the Dockerfile's health check and uses its own probes, which can point at `/healthz` and `/readyz` separately. Rejected: `/healthz` for the health check, under which Docker would call the container healthy while every promotion fails.

### Shutdown waits up to 5 seconds for requests in flight

On SIGTERM uvicorn stops taking connections, lets running requests finish for at most `GRACEFUL_SHUTDOWN_SECONDS` (5) and runs the app's shutdown. In the container it then exits with code 0. (uvicorn raises the signal again at the end; Linux ignores SIGTERM for process 1 when it has no handler, so the exit stays 0. Outside a container the shell sees 143, the usual code for a stop by SIGTERM.) Docker kills 10 s after SIGTERM and Kubernetes after 30 s; 5 s stays inside both, and the slowest request takes milliseconds. The image starts Python directly (`CMD` in exec form), so the signal reaches uvicorn, not a shell. Rejected: uvicorn's default, no limit, where one open connection holds the stop until Docker kills the process.

### A storage failure is a 503 that says nothing changed

When the history cannot be read or written, the answer is 503 with the reason, and for a write "nothing was changed"; the half-written temporary file is removed, so a full disk gets that space back. 503 tells the client that the request was fine and may work later, which is true of a full disk. The reason in the answer is the operating system's (`No space left on device`), without the file's path; the path is in the log line. Rejected: 500, which says "bug"; 507 Insufficient Storage, a WebDAV code that clients do not treat in any special way.

### A broken history stops the start

If the history file exists but cannot be read or is not shaped like a history, the app does not start, with exit code 1 and one log line. A missing file is a first start, and the app writes a new history with f16. Rejected: starting anyway, which would pass every start check and then fail each request that needs the history.

### Errors in result files name the file

A result file that is not JSON, lacks a field or has the wrong shape used to stop the start with a bare `JSONDecodeError`, `KeyError` or `TypeError`. Each is now a `DataError` that names the file (and the field, when one is missing), like the missing-file error already did. Rejected: a schema library such as Pydantic models for the files, a second description of eight files that the tests already check against the benchmark.

### CI starts the app the way the README does

The `compose` job runs `docker compose up --build --wait` on a clean checkout, the quick start's command. It asks for health, readiness, the page and the q4_k_m decision, checks that a request id comes back and that every log line parses as JSON, promotes q8_0, stops the app (exit code 0 and the shutdown line), starts it again and finds q8_0 still current, and starts it once with `RELEASE_GATE_DATA=/nowhere` (exit code 1, one `startup failed` line). It replaces the job that ran `docker build` and `docker run`, which tested neither the compose file nor the volume nor the shutdown. `jq`, which the job uses to read the answers, is already on GitHub's runners.

### `python -m release_gate.cli` and `action.yml` use only the standard library

Teams running an evaluation in GitHub Actions want one step that reads two per-question JSON or JSONL files and fails the build on `hold` (exit code 1) or `cannot tell` (exit code 2, or 0 with `--allow-cannot-tell`), without building a container or installing FastAPI and uvicorn. Because `stats.py`, `compare.py`, `gate.py` and `data.py` import only the standard library, `cli.py` uses `argparse` and `action.yml` runs `python3 -m release_gate.cli` directly with `PYTHONPATH` pointed at the action checkout, passing every input through `env:` so untrusted values never enter the shell text. Rejected: Click or Typer, an extra install in every caller's job; a Docker action, which adds image pull or build time for a millisecond check.
