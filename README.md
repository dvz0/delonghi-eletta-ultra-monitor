# Eletta Monitor

![License](https://img.shields.io/badge/license-MIT-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688)
![React](https://img.shields.io/badge/React-19-61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178C6)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)

A local monitor for a De'Longhi Eletta Ultra on My Coffee Lounge.

It shows status, alerts, counters, and the drinks the machine has on the menu.

Not affiliated with De'Longhi. Eletta and My Coffee Lounge are their trademarks.

## Compatible models

| Model | Notes |
| --- | --- |
| **ECAM47080** | Eletta Ultra. Verified end-to-end (LAN handshake + cloud shadows + UI). |
| ECAM47070 | Eletta Ultra sibling. Same cloud family. Drink names for some recipe IDs were checked on this SKU. |
| ECAM47075 | Eletta Ultra sibling. Same cloud family. Drink names for some recipe IDs were checked on this SKU. |
| ECAM47075TXB | Eletta Ultra sibling. Same cloud family. Drink names for some recipe IDs were checked on this SKU. |

Anything else on My Coffee Lounge is untested. If the shadows look the same it may work — open an issue if it does (or if it doesn't).

## Start

```bash
cp .env.example .env
make up
```

Then open http://localhost:8787

`make up` builds the image and starts Compose. The UI is built inside the image, so the host does not need Node. History lands in `./data/history.db` and survives restarts.

```bash
make logs
make down
make test
```

`make test` runs the Python checks on the host. It does not start the monitor.

Prefer Compose. If you want the raw image instead:

```bash
docker build -t eletta-monitor .
docker run --rm -p 8787:8787 --env-file .env -e DATA_DIR=/app/data -v "$(pwd)/data:/app/data" eletta-monitor
```

## Variables

| Variable | Meaning |
| --- | --- |
| `MCL_EMAIL` | My Coffee Lounge account |
| `MCL_PASSWORD` | Password for that account |
| `MCL_SERIAL` | Serial from the sticker on the machine. Cloud `/devices` can show a different string for the same box — LAN auth wants the sticker. |
| `MCL_HOST` | Machine IP on the LAN |
| `MCL_POOL` | `EU`, `EU_US`, or `CH`. Empty tries EU first. |
| `REFRESH_SECONDS` | Seconds between reads. Floor is 30. |
| `CONTROL_ENABLED` | Reserved. |
| `DATA_DIR` | Where `history.db` lives. Compose sets `/app/data`. |

Note: keep `.env` on the machine. Do not commit it.

## What each cycle does

The JWT stays in memory while it has more than 24 hours left. Same for the machine entry from `/devices`. If the cloud rejects the token, we log in once more and retry.

LAN only checks the handshake, then closes. Real data comes from the cloud shadows. A history row is written only when state, mode, alerts, or the LAN/cloud link actually changes — latest 40 rows, nothing more.
