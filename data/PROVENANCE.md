# Where these files come from

Every number release-gate shows is read from the files in this folder. They are unchanged copies of result files from the benchmark repository
[zuhalsicim/sql-under-compression](https://github.com/zuhalsicim/sql-under-compression), commit `1dfa47d9e649bb76e8549eb45c7ada8430b7e790`.

| Folder here | Folder there | What release-gate reads from it |
|---|---|---|
| `results/` | `results/` | File size, peak memory, tokens per second, seconds per question. A run with 200 questions, all four precisions on one machine. |
| `results-full-dev/` | `results-full-dev/` | Execution accuracy and the answer to every single question. A run with all 1034 questions of the Spider development set. |

Model: Qwen2.5-Coder-1.5B-Instruct, compressed with pruna 0.3.5 to four precisions (`f16`, `q8_0`, `q5_k_m`, `q4_k_m`) and run with llama.cpp on 2-CPU GitHub machines.
How the files were made is described in the README of the benchmark repository.

The files hold the SQL the model wrote. They do not hold the Spider questions or the reference queries.

To copy them again:

```
python scripts/copy_data.py ../sql-under-compression
```
