# IWM$ Operations Runbook (Phase 6–7)

Paper only. Live trading is technically disabled; nothing in this
runbook enables it. Spec refs: failure §10, security/recovery/alerting
§11, Guardian §7.

## Start / stop

```bash
make install        # once: venv + dev deps
cp .env.example .env  # fill local values; never commit .env
make dev            # API on http://127.0.0.1:8000
curl http://127.0.0.1:8000/system/health   # aggregated health
curl http://127.0.0.1:8000/system/session  # IST session state
curl http://127.0.0.1:8000/alerts          # recent alerts (no secrets)
curl http://127.0.0.1:8000/paper/portfolio # durable positions/orders/PnL
```

Stop with `Ctrl+C`. Optional Docker infra: `make infra` /
`docker compose down`. Frontend: see `frontend/README.md`.

## Market session (IST)

| State | Window | Entries |
| --- | --- | --- |
| PRE_OPEN | 09:00–09:15 | no |
| OPEN | 09:15–15:15 | **yes** |
| CLOSING | 15:15–15:30 | no — square-off warning window |
| CLOSED | otherwise | no |
| HOLIDAY | weekends + configured holidays | no |

Holidays are configuration: `IWM_MARKET_HOLIDAYS=2026-01-26,2026-03-03`
and/or `IWM_HOLIDAY_FILE=path` (one ISO date per line). This is a
placeholder calendar — keep it updated from the exchange calendar;
an unlisted special session fails closed for entries. Paper proposals
outside OPEN are rejected with `SESSION_<STATE>`; research/backtest
endpoints are unaffected.

## Durable paper state (Phase 7)

Paper positions, orders/fills, cash/PnL, kill-switch, Guardian
idempotency/recent-entry guards, and failure state + audit persist in
SQLite at `IWM_STATE_PATH` (default `data/paper-state.db`, schema v1,
WAL + `synchronous=FULL`). Every fill, mark exit/trailing update,
kill-switch change, and failure transition writes one atomic
transaction snapshot with a SHA-256 checksum; a crash mid-write
leaves the old or the new snapshot, never half of one.

Startup semantics are fail-safe:

- **First-ever startup:** fresh paper account, failure state NORMAL.
- **Restart with prior state:** state is restored, then the failure
  machine is forced into **RECOVERY**. Entries stay blocked until
  reconciliation passes:
  `POST /system/reconcile {"reconciled": true, "actor": "<you>", "reason": "..."}`.
  Unknown/manual-origin positions can never reconcile clean. A failed
  reconciliation returns to Trading Halted. Crashing during recovery
  restarts into RECOVERY again — never into NORMAL.
- **Corrupt state** (not SQLite, integrity/checksum failure, invalid
  payloads, or a schema newer than the code): TRADING_HALTED + kill
  switch engaged, `PAPER_STATE_CORRUPT` gate on proposals, and the
  suspect file is **never overwritten**. Restore it from backup
  (below) or move it aside deliberately and start fresh.

Kill switch via API: `POST /system/kill-switch {"engaged": true}`;
disengaging requires `{"engaged": false, "reconciled": true}` and a
NORMAL failure state. Stop still never cancels or liquidates.
`GET /paper/portfolio` shows positions/orders/PnL; unrealised PnL is
`null` (unknown) without marks — `POST /paper/portfolio/marks`
values it at supplied marks. The terminal UI surfaces session,
failure/reconciliation, alerts, and the durable portfolio live;
SYNTHETIC research panels are unchanged.

## Failure states

`Normal → Degraded → Trading Halted → Recovery → Reconciliation → Normal`

- **Degraded:** non-critical impairment (e.g. validated backup
  provider). Visible banner; Guardian still fail-closed for entries.
- **Trading Halted:** stale feed, unknown exposure, kill switch,
  limit breach, Guardian/DB down. No new orders; monitoring continues.
- **Recovery:** components restarting/reconnecting. No orders.
- **Reconciliation:** state verified against paper/broker ledger.
  Only a reconciliation **pass** returns to Normal — there is no
  direct impaired → Normal transition, and failed reconciliation
  returns to Trading Halted.

Every transition is audited (from/to/reason/actor/time) in the
failure machine. Paper proposals while impaired are rejected with
`FAILURE_STATE_<STATE>` and a warning alert is recorded.

## Kill switch: Stop ≠ Cancel ≠ Liquidate (§7.7)

- **Stop** (kill switch): blocks all new platform orders immediately.
  Cancels nothing, liquidates nothing. Disengaging requires a
  reconciliation check.
- **Cancel:** separate explicit request per order; status must be
  verified broker-side (`CANCEL_REQUESTED` ≠ `CANCELLED`).
- **Liquidate:** separate, explicitly authorised emergency procedure
  only. **No failure path auto-liquidates.**

## Alerts

In-platform first (`GET /alerts`), Telegram second. Telegram is
disabled unless both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are
set in `.env` (env only, never commit/chat). WARNING+ alerts are sent
externally; delivery failure never crashes the trading path. Alert
and log text is secret-redacted. Independent heartbeat monitoring
(spec §11.4) is still an operator TODO before any live consideration.

## Backup / restore

```bash
python scripts/backup.py backup                 # snapshot SQLite + journal
python scripts/backup.py verify data/backups/backup-<timestamp>
python scripts/backup.py restore data/backups/backup-<timestamp> data/ --force
```

- Sources: `IWM_STATE_PATH` (default `data/paper-state.db`),
  `IWM_SQLITE_PATH` (default `data/iwm.db`),
  `IWM_JOURNAL_PATH` (default `data/journal.db`); destination root
  `IWM_BACKUP_DIR` (default `data/backups`).
- Each backup is a timestamped directory with `manifest.json`
  (SHA-256 + size per file). Restore verifies checksums **before**
  writing and refuses to overwrite without `--force`.
- SQLite files are copied via the sqlite3 backup API (WAL-safe).

### RPO / RTO targets (spec §11.3)

| Environment | RPO | RTO |
| --- | --- | --- |
| Dev/research | 24 h | best effort |
| Paper | 5 min journal/decisions | 1 h |
| Live (future) | 0 orders/audit; 5 min other | 15 min to Halted + reconciled |

A backup that has never been restored is treated as no backup: run a
restore drill (backup → verify → restore to a scratch dir → open the
DB) regularly and after schema changes. Scheduling (cron), encryption,
and an off-machine copy are operator responsibilities not yet wired.

## Incident steps

1. **Feed stale / provider down:** system degrades or halts; entries
   blocked. Check `/system/health` + `/data/health`; do not force
   entries. On recovery, pass through Reconciliation before Normal.
2. **Unknown/manual position:** new orders blocked. Reconcile and
   resolve via audited procedure; never delete the record to unblock.
3. **Process/machine crash:** restart (`make dev`). Durable paper
   state is restored and the system enters RECOVERY automatically;
   verify positions/PnL in `GET /paper/portfolio`, then pass
   reconciliation (`POST /system/reconcile`) before entries resume.
   If state reports corrupt, do not delete it — restore from the
   latest verified backup and investigate.
4. **Disk full / backup failure:** halt entries if journal/audit
   cannot persist; free space, take a fresh backup, verify it.
5. **Suspected secret leak:** rotate the credential at the provider,
   update `.env`, check git history — secrets must never be in repo,
   logs, alerts, or chat.

## Failure-test matrix

Implemented in `tests/test_ops.py` and `tests/test_durable_paper.py`
(restart recovery + reconciliation gate, failed/unknown-origin
reconciliation, corrupt/tampered/newer-schema fail-closed, atomic
save rollback, mark-exit PnL persistence, API portfolio/reconcile/
kill-switch): stale-feed halt (F-04), provider
degraded→halted, unknown exposure (F-11), kill-switch separation
(F-14), session-closed rejection, recovery-without-reconciliation
blocked, alert/log redaction, backup/restore checksum + tamper
detection (F-12 drill). Broker-dependent scenarios (F-02/F-07/F-13)
await a real provider integration.
