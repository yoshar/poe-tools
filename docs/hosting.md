# Hosting on Cloudflare

The app runs in one [Cloudflare Container](https://developers.cloudflare.com/containers/) built from this repository's
`Dockerfile`. Its database is [Cloudflare D1](https://developers.cloudflare.com/d1/), which is SQLite. On your own computer the same
app uses a plain SQLite file. The parts for Cloudflare:

- `cloudflare/worker.ts` starts the container when someone visits, passes requests to it, and stops it after 10 minutes without any.
  It also runs the app's SQL on D1; only the container can ask it to.
- `cloudflare/wrangler.jsonc` has the settings, including the schedule: every 30 minutes, poe.ninja is refreshed, and the weekly
  sources when they are due.
- `app/d1.py` is what the app uses in place of a normal database connection.

The first visit after a quiet spell waits a few seconds while the app starts.

## First time

You need Node.js 22 or newer and Docker Desktop running. Run the commands in the `cloudflare` folder unless a step says otherwise.

1. **Cloudflare.** Turn on the Workers Paid plan ($5 a month) in the dashboard. Then:

   ```bash
   npm install
   npx wrangler login
   ```

2. **Database.** `enam` is eastern North America. For another place, use the
   [closest hint](https://developers.cloudflare.com/d1/configuration/data-location/) here and for `LOCATION` in `wrangler.jsonc`.

   ```bash
   npx wrangler d1 create poe-tools --location enam
   ```

   If it offers to add the database to your configuration, say no: it is already there.
3. **Copy your local data** (optional). Do this before the first deploy, while the database is empty. If your data is still in the
   old Postgres database, first follow "Copy your old database" in the README. In the repository folder, with the app running:

   ```bash
   docker compose exec web python -m app.copy_data to-d1 /data/d1.sql
   docker compose cp web:/data/d1.sql cloudflare/d1.sql
   ```

   Then in `cloudflare`: `npx wrangler d1 execute poe-tools --remote --file d1.sql`

4. **Secrets.** Each command asks for the value. If it asks whether to create the Worker, say yes.

   ```bash
   npx wrangler secret put SECRET_KEY        # random, at least 32 characters
   npx wrangler secret put REFRESH_TOKEN     # random, at least 32 characters, not the same one
   npx wrangler secret put ADMIN_PASSWORD    # at least 12 characters
   ```

   For a random value: `node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"`

5. **Deploy.** `npx wrangler deploy` prints the site's address. Cloudflare can need several minutes before the first visit works.
6. **Check the sources.** Wait for the next half hour, then open `/refreshes`. poe.ninja has to say OK. The PoE Wiki's firewall
   refuses some data centers; if it refuses this one, the site keeps its last good data and says so there.
7. **Lock Admin.** In the dashboard, add a self-hosted [Access](https://developers.cloudflare.com/workers/configuration/cloudflare-access/)
   application for the site's address with the path `admin`, and allow only your email address. The admin password still applies.

## Later

- **Deploy a change:** `npx wrangler deploy` again. To deploy by itself on every merge, connect the repository under the Worker's
  Settings > Builds, with `cloudflare` as the root directory.
- **See the logs:** `npx wrangler tail`, or the Worker's and the container's pages in the dashboard.
- **Try it locally:** put the three secrets in `cloudflare/.dev.vars` (never commit it) and run `npm run dev`. For everyday work,
  `docker compose up` is still simpler.
- **Go back in time:** D1 keeps 30 days of history by itself. `npx wrangler d1 time-travel restore poe-tools --timestamp=2027-01-31T12:00:00Z`
  puts the database back as it was then. It replaces what is there now, and prints how to undo that.
- **Keep a copy of your own:** `npx wrangler d1 export poe-tools --remote --output backup.sql`. It is ordinary SQL that SQLite can
  read anywhere, which is also the way to move away from Cloudflare.

## What grows with visitors

- **D1** is part of the $5 plan: 25 billion rows read, 50 million rows written and 5 GB stored a month. Writing doesn't depend on
  visitors, only on the refreshes: 12,000 prices that all change every half hour would come to about 26 million rows a month.
  Storage beyond 5 GB is $0.75 per GB a month. Price history is what fills it; lower `HISTORY_FULL_DAYS` if it gets close.
- **The container** is billed for memory while it runs, at most about $7 a month on top of the plan, and for the CPU it uses.
- **Only one copy** of the app may run: it numbers new rows, and the login limit and the remembered answers are in its memory.
