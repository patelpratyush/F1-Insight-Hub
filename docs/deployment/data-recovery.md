# Getting the data back

> Done: the database was restored from the R2 backup on 2026-12-31. Now: [production-status.md](production-status.md).

Written 2026-12-30. **There is a deadline, so do step 1 first.**

## Where the data is

| Data | Where | State |
|---|---|---|
| Accounts, favourites, fantasy teams | Railway Postgres, and the daily dump in R2 | Probably recoverable from R2 |
| Results, standings, predictions, news | The same two places | Recoverable; most can also be fetched again |
| Lap traces (Parquet) | Cloudflare R2 | Not on Railway, so not affected |
| Database password, signing secrets | Railway and Vercel settings | Copy them while you can still open the project |

Why "probably": backups to R2 ran daily from 2026-12-14, and one was restored and checked row by row on 2026-12-17
(`docs/runbooks/restore-drill.md`). The last Railway deployment was on 2026-12-20. Nobody has looked in the bucket since, and no
key to it was available when this was written. Nothing here is known to be lost.

**The deadline.** [Railway says](https://docs.railway.com/pricing/free-plan) that volumes made on a trial account are deleted
30 days after its credits run out, and that a stopped volume can't be read. If the credits ran out around 2026-12-20, that is
around **2027-01-19**. Your Railway account shows the real date.

## Step 1: check the R2 backups (5 minutes, free, changes nothing)

1. Cloudflare dashboard > R2 > `f1-telemetry` > folder `backups/`. Note the newest file: `backups/2026/12/DD/f1-….dump`.
2. If it is from the last day the site worked, you have everything. Download a copy to your own disk. It holds email addresses
   and password hashes: keep it private, and never commit it.
3. Backups delete themselves after 30 days, but only when a new backup runs. Nothing is running, so they stay. **Before turning
   on the new backup job, keep that downloaded copy**, because its first run removes any backup older than 30 days.

## Step 2 (only if step 1 finds no recent backup): Railway's own copy

1. Open the project in Railway. **Don't delete anything**, and don't remove the Postgres service or its volume.
2. After a trial Railway offers a permanent [Free plan](https://docs.railway.com/pricing/free-plan): $5 of usage a month, no
   card, up to 3 services at 0.5 GB of memory each and one 0.5 GB volume. Choose "Switch to the Free plan" on the Plans page,
   then redeploy **only Postgres**. Whether switching also stops the 30-day deletion isn't documented; ask their support.
3. With Postgres running, turn on its public address (Postgres > Settings > Networking) and copy it straight into the new
   database with `move_database.py --source-url` ([database-migration.md](database-migration.md)). That only reads from Railway.
4. If the Free plan won't start it, one month of Hobby ($5) will. That is your decision; nothing here needs it.

## Step 3: if both are gone

| | Can it be rebuilt? | How |
|---|---|---|
| Calendar, results, standings since 2018 | Yes, exactly | `run_once --reprocess season --season 2025`, once for each year, from Jolpica |
| Laps, stints, pit stops since 2023 | Yes, exactly | `run_once --reprocess laps --season 2025`, from OpenF1 |
| Lap traces since 2023 | Yes, exactly | Three sessions in each run, newest first, until done; also from OpenF1 |
| Predictions | Yes, with a note | Made by the `season` command from the ratings before each race. The page says they came after the race |
| Prediction history with its original dates | **No** | |
| Accounts, favourites, alerts, fantasy teams | **No** | People would sign up again |
| Old news headlines | **No**, only what the feeds still list | |

Tried on 2026-12-30 with an empty local database: the whole 2025 season took 3 min 34 s (24 races, 1,078 results, standings and
24 predictions), and one race weekend's laps 15 s (1,231 laps, 207 stints). The steps: [database-migration.md](database-migration.md#starting-empty).

## One known fault in the old data

Until this branch, laps and telemetry for **2025** were credited by the car numbers drivers use now. In 2026 car 1 is Norris's,
so Verstappen's 2025 laps were filed under Norris. The code is fixed. Data already in production has to be fetched again once,
after the move: [scheduled-jobs.md](scheduled-jobs.md#repairing-2025).
