# Requirements (draft v0.1)

## 1. Scope
Monitor Turkish airspace using OpenSky Network ADS-B data: ingest, record/replay,
live map, Kalman-based tracking and anomaly detection.

## 2. Functional requirements
| ID | Requirement | Phase |
|---|---|---|
| FR-1 | Fetch aircraft states for the Turkey bounding box via OpenSky OAuth2 | 1 |
| FR-2 | Record every fetched snapshot to Parquet | 1 |
| FR-3 | Replay a recording at real-time or accelerated speed | 1 |
| FR-4 | Show aircraft, heading and track trail on a Leaflet map | 2 |
| FR-5 | Track aircraft with a constant-velocity Kalman filter (numpy, from scratch) | 3 |
| FR-6 | Detect emergency squawks (7500/7600/7700), sudden altitude loss, signal loss, holding patterns | 4 |

## 3. Non-functional requirements (measurable)
| ID | Requirement | Target | How measured |
|---|---|---|---|
| NFR-1 | API credit usage | ≤ 4000 credits/day | `X-Rate-Limit-Remaining` log |
| NFR-2 | Live polling interval | 10 s | config value |
| NFR-3 | Recording length for development | ≥ 1 h | recording metadata |
| NFR-4 | Tracking accuracy (synthetic data) | Position RMSE ≥ 30 % lower than raw measurements | metrics script |
| NFR-5 | Anomaly detection (synthetic injection) | Precision ≥ 0.70, recall ≥ 0.90 | metrics script |
| NFR-6 | Runs on CPU on an ordinary laptop | no GPU required | — |
| NFR-7 | New user can run the project | ≤ 5 min from README | manual test |
| NFR-8 | Algorithmic code test coverage | ≥ 80 % | pytest-cov |

## 4. Constraints
- Zero budget: free tools and services only.
- No secrets in the repository.
- Development and tests use recorded data (replay), not live API calls.

## 5. Open questions
- Read secrets from .env or credentials.json?