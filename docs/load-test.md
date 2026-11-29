# Demo load test

Use a disposable demo stack and its own database. Each virtual student registers
a unique test account, finds the original demo subject, asks cited questions,
and runs the timed MCQ create, autosave, submit and results workflow. The script
checks that the study stream reaches its completion event.

```powershell
python -m pip install "locust>=2.36,<3"
New-Item -ItemType Directory -Force output/load | Out-Null
python -m locust -f locustfile.py --headless --host http://127.0.0.1:3300 -u 50 -r 5 -t 3m --csv output/load/50
python -m locust -f locustfile.py --headless --host http://127.0.0.1:3300 -u 100 -r 10 -t 3m --csv output/load/100
```

Use separate prefixes for repetitions. Record the Docker resources, build
commit, run length, ramp-up rate, database state and number of test users
spawned. Keep raw CSV reports in ignored `output/`.
[Locust headless runs](https://docs.locust.io/en/stable/running-without-web-ui.html)

| Users | Requests | Failures | RPS | p50 ms | p95 ms | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 50 | TBD | TBD | TBD | TBD | TBD | |
| 100 | TBD | TBD | TBD | TBD | TBD | |

Report registration, study and each timed practice endpoint individually if
latency or errors differ. The demonstration uses deterministic model
responses. Measure real-model and voice performance separately.

## Local smoke results

One 45-second run per profile on 2026-11-29 used the Compose demo with Docker
Desktop on Windows, 20 reported CPUs and 7.6 GiB of Docker memory. The same
host ran Locust 2.47.0 and development checks. PostgreSQL was freshly seeded
before the 50-user run, and the 100-user run reused the database.

| Users | Ramp-up/s | Requests | Failures | RPS | p50 ms | p95 ms | Study p95 ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 5 | 2,370 | 0 | 52.89 | 28 | 150 | 260 |
| 100 | 10 | 2,835 | 0 | 62.67 | 620 | 1,500 | 3,300 |

Use the commands above with `-t 45s` and `--stop-timeout 8` to repeat the
short runs. These samples measure the local demo under load.
