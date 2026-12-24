# SpoofGuard Sim

[한국어](README.md) | English

SpoofGuard Sim is a simulator that tests how well an uncrewed surface vessel resists GPS spoofing. GPS spoofing is an attack that sends false GPS signals to move the position a receiver reports. The project also has a Three.js viewer that replays the runs.

Most detailed documents in `docs/` are in Korean. This file gives the main facts in English.

## What it does

- Replay: the viewer shows two copies of the same vessel side by side. Both receive the same spoofed GPS signal. One copy has the detector off and one has it on. The viewer also shows other ships from AIS (Automatic Identification System) data. It shows collision avoidance, collisions, and groundings, and a COLREG (international collision rules at sea) monitor. It also shows a synthetic chart with depth, land, reefs, buoys, current, and wind.
- Detection limit curves: the simulator runs thousands of runs with different spoofing rates and noise seeds. It reports the detection rate and false alarm rate of each detector, and the near-miss rate with and without the detector.
- Detector comparison: it compares a rule detector (before and after calibration), a CUSUM detector, a fused detector, and an ML detector (logistic regression). All detectors use the same false-alarm budget and the same seeds. Paired McNemar tests decide which detector is better. Results: [docs/detector-comparison.md](docs/detector-comparison.md).
- Detector plug-ins: other researchers can add their own detector as one Python class. The `bench` command compares it with the built-in detectors under the same scenarios, seeds, false-alarm budget, post-alarm navigation, and accident metrics. Guide and example: [docs/plugins.md](docs/plugins.md).
- Baseline detector: a Kalman filter innovation test (the standard method in the literature) is included as a plug-in (`spoofguard.baselines`). It is compared with the built-in detectors under the same conditions. Results: [docs/detector-design.md §13](docs/detector-design.md) (in Korean).
- Sensitivity analysis: the tool changes one setting at a time (speed log, gyro, GPS noise, and current). It shows how much the results depend on the simulator's assumptions (`tools/sensitivity.py`). Results: [docs/detector-design.md §14](docs/detector-design.md) (in Korean).
- Threat model: the document defines the attacker's goals, capabilities, and four levels of knowledge. It gives a detection limit (the mimicry bound) that no detector can pass if it uses only GNSS, gyro, and speed log data. It also gives a closed-form model of the CUSUM detector. The simulator and the real voyages test both (`tools/threat_bounds.py`). Results: [docs/threat-model.md](docs/threat-model.md) (in Korean).
- Simulated attacker: eight attack types. They are GPS spoofing (slow drift, jump, accelerating drift, oscillation, detector-aware drift), GPS jamming, jamming followed by spoofing, and a fake AIS ship. Nine attack scenarios give each attack a goal, for example a collision or a grounding. Results: [docs/attacks.md](docs/attacks.md).
- Real waters: scenarios for New York Upper Bay and the Golden Gate use NOAA electronic charts (ENC) and real NOAA AIS records. These scenarios are for testing only. Calibration and training do not use them. An Øresund crossing scenario uses Danish Maritime Authority AIS data. The sample is not in this repository, so you must build it yourself. Details: [docs/real-data.md](docs/real-data.md).
- Measured voyage check: a 52-hour record from the NOAA ship Oscar Dyson (GNSS, gyro, and speed log) tests the detectors. Fast current changes in narrow channels gave the CUSUM and ML detectors 19 to 22% false alarms with the default thresholds. A separate narrow-channel noise profile (`channel`) adds these changes and has its own thresholds. The cost is lower detection of slow spoofing. Details: [docs/real-data.md §7](docs/real-data.md) and [docs/detector-design.md §12](docs/detector-design.md) (Korean). Voyages of four more NOAA ships show that on the open sea the default thresholds keep false alarms at 0.0 to 0.7%. In harbor approaches, the default thresholds give the CUSUM and ML detectors 10.0% false alarms. This is above the 5% false-alarm budget. Use `random` on the open sea, and use `channel` in harbor approaches and narrow channels ([docs/real-data.md §8](docs/real-data.md), Korean).
- Experiment automation: one configuration file runs every combination of scenario, attack type, rate, seed, threshold, avoidance, and detector. It writes CSV, JSON, and a report.
- Logs: the tools export v2 logs (JSON, NDJSON, CSV), convert them between formats, and find schema errors in them. An optional relay server streams an NDJSON file over WebSocket, so a program outside the browser can show live data.

The simulator is one Python package that uses numpy. The command line, the API server, and the workers run the same code. The browser does not compute. It only draws results.
The system has three tiers: frontend (nginx), api (FastAPI) with workers, and db (PostgreSQL). Design: [docs/design-3tier.md](docs/design-3tier.md). Log schema v2 and module interfaces: [docs/design-v2.md](docs/design-v2.md).

## Run with Docker

Docker is the easiest way to run the full system. Run these commands in the repository root.

```bash
mkdir -p secrets && openssl rand -hex 24 > secrets/db-password.txt && chmod 600 secrets/db-password.txt
docker compose up -d --build
```

The first command creates the database password. You run it one time only. The viewer then opens at http://localhost:8080 on your computer only. To change the address, set `SPOOFGUARD_PORT` and `SPOOFGUARD_BIND`.

To stop the system, run `docker compose down`. This keeps the database and store volumes. To delete them too, run `docker compose down -v`.

| Service | Image | Job | Host port |
|---|---|---|---|
| frontend | `docker/frontend.Dockerfile` (nginx) | Serves the viewer and the precomputed data, and forwards `/api` and `/ws` to the api | 127.0.0.1:8080 |
| api | `docker/api.Dockerfile` (Python 3.12) | Runs short computations, caches results, accepts jobs, serves experiments and statistics, streams live data | None |
| worker ×2 | Same image as api | Runs queued jobs: experiments, detector comparison, attack evaluation, large curves, ML training, calibration | None |
| db | `postgres:16.6-alpine` | Stores jobs, experiments, run results, statistics, and model and parameter versions | None |

The api, workers, and db connect only to an internal network. They have no route to the host or to the internet. All containers use a read-only root file system, drop all Linux capabilities, and set `no-new-privileges`.

To publish the viewer on the internet through a Portal tunnel, see [docs/deploy.md](docs/deploy.md).

## Run without Docker

For development, start PostgreSQL, the api, and a worker yourself. You need PostgreSQL 14 or later.

```bash
python3 -m venv .venv && .venv/bin/pip install -r python/requirements.txt -r python/requirements-api.txt pytest httpx
createdb spoofguard
export SPOOFGUARD_DB="dbname=spoofguard" SPOOFGUARD_DEV_USER=local SPOOFGUARD_STORE=$PWD/results/store PYTHONPATH=$PWD/python
.venv/bin/python -m spoofguard api --port 8791 --static .
```

In a second terminal, start a worker with `.venv/bin/python -m spoofguard worker`. The viewer and the api are then at http://127.0.0.1:8791.

If no api is available, the viewer shows only the precomputed results in `data/`. For example, this occurs with a static file server or with no network.

## Command line

Run these commands in the `python/` folder after you install the requirements.

```bash
../.venv/bin/python -m spoofguard export --scenario multi --spoof drift -o ../log.json      # one replay log (v2)
../.venv/bin/python -m spoofguard sweep --scenario headon --seeds 100 -o ../curve.json      # detection limit curve
../.venv/bin/python -m spoofguard experiment experiments/quick.json -o ../results/quick     # experiment automation
../.venv/bin/python -m spoofguard calibrate --budget 0.05 --seeds 1000                    # calibrate detector thresholds
../.venv/bin/python -m spoofguard compare --seeds 200 -o ../results/compare                # compare the detectors
../.venv/bin/python -m spoofguard calibrate --profile channel --seeds 1000                 # thresholds for the narrow-channel profile
../.venv/bin/python -m spoofguard compare --profile channel -o ../results/compare-channel   # compare under the narrow-channel profile
../.venv/bin/python -m spoofguard attacks --seeds 100 -o ../results/attacks                # evaluate attack types
../.venv/bin/python -m spoofguard bench --plugin examples/plugins/velocity_consistency.py:VelocityConsistency -o ../results/bench
../.venv/bin/python -m spoofguard bench --plugin spoofguard.baselines:KalmanNis --seeds 200 -o ../results/bench-kf/random
../.venv/bin/python tools/sensitivity.py run --profile random -o ../results/sensitivity
../.venv/bin/python tools/sensitivity.py report ../results/sensitivity
../.venv/bin/python -I tools/threat_bounds.py bound                                        # test the mimicry bound
../.venv/bin/python -m spoofguard precompute ../data                                        # rebuild the viewer data
```

The Korean [README.md](README.md) lists all commands, including log conversion, ML training, and the tools that build charts and AIS samples.

If you change the simulator, run `precompute` again. If you do not, the viewer shows old results when no api is available. If you change the noise model or the ML features, rebuild in this order: `ml dataset`, `ml train`, `calibrate`, `precompute`, `compare`.

## Tests

```bash
npm run test:py               # simulator, COLREG, avoidance, AIS, experiments, logs, server, api (no database)
node --test tests/web/unit/   # browser module unit tests
npm install && npm run test:e2e   # viewer end-to-end tests with Playwright
npm test                      # all three
```

For the PostgreSQL integration tests, set `SPOOFGUARD_TEST_DB="dbname=postgres"` before `npm run test:py`. The tests create and delete a temporary database.

## Simulation model

- Own ship: length 40 m, draft 3 m, commanded speed 6 m/s (11.7 kn). The planned route is a straight line to the north. The ship trusts GPS and follows the route. After an alarm, it uses dead reckoning instead. Dead reckoning is a position estimate from heading, speed, and time.
- Ship motion: a PD autopilot drives the rudder (±35°, 2.3° per second). A first-order Nomoto model gives the turn (K 0.12, T 13 s). Turns and head wind reduce speed. Cross wind pushes the ship sideways. The tactical diameter is about 120 m.
- Chart: a synthetic harbor approach channel with a coast, an island, three reefs, a wreck, a fish farm, and IALA B buoys. If the water is shallower than the draft, or if the ship enters an obstacle, the ship grounds.
- Current and wind: a flood current along the channel, an eddy behind a headland, a background current with slow changes, and short current events. The wind has a mean of 9 m/s and gusts. Dead reckoning does not know the current or the leeway. After an alarm, it adds the apparent current that the detector estimated while GPS was trusted.
- Attacker: the attacker moves the GPS position away from a target ship or reef. The autopilot then steers the real ship toward that target.
- Detectors: the residual is the distance between the GPS position and the dead-reckoning prediction. If the residual stays above a threshold for 5 seconds, the rule detector gives an alarm. The CUSUM detector adds up changes in the apparent current. If either of these two detectors gives an alarm, the fused detector gives an alarm. The fused detector is the default. Calibration sets each threshold so that 5% of spoof-free runs give a false alarm. New York and the Golden Gate use their own calibration. Details: [docs/detector-design.md](docs/detector-design.md).
- Post-alarm navigation: after an alarm, the ship ignores GPS. It uses dead reckoning from a position and current estimated before the spoofing started. If GPS stops without an alarm, dead reckoning starts from the filter position with its current lag removed.
- Noise profiles: `fixed` is for demonstrations. `random` draws the current, current events, GPS glitches, sensor errors, and spoofing start and direction for each seed. Detection curves and calibration use `random`.
- Collision avoidance: the safe distance is 220 m, and the look-ahead time is 300 s. Avoidance uses the position, course, and speed that the ship believes. Spoofing therefore also fools avoidance. Other ships do not avoid, and their direction comes from AIS course over ground.
- The COLREG monitor uses the true position. The monitor counts a violation of rules 13 to 17 one time for each run, other ship, and rule.
- A collision is a distance of 50 m or less. A near miss is a distance of 200 m or less.
- The multi-ship scenario uses a synthetic AIS sample (Busan approach, five ships). Real AIS records are in the New York and Golden Gate scenarios (NOAA, 2023-06-01) and in the local Øresund scenario (DMA, 2025-03-12).

## Log format

The v2 log schema (`spoofguard.log/2`) is in [docs/design-v2.md](docs/design-v2.md) section 2. NDJSON and WebSocket messages are in section 3. The tools also read v1 logs. Use `python -m spoofguard log convert` to change the format and `log validate` to check a log.

## License and citation

The code uses the MIT license ([LICENSE](LICENSE)). The copyright holder is StudiedPeople. [THIRD_PARTY.md](THIRD_PARTY.md) lists the sources and terms of the chart and AIS data in this repository, and the licenses of the libraries. If you use SpoofGuard Sim in research, cite it with the data in [CITATION.cff](CITATION.cff).
