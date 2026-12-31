# Hosting on Cloudflare

The app runs in one [Cloudflare Container](https://developers.cloudflare.com/containers/) built from this repository's
`Dockerfile`. The database is Postgres at [Neon](https://neon.com). Everything for Cloudflare is in `cloudflare/`:

- `worker.ts` starts the container when someone visits, passes requests to it, and stops it after 10 minutes without any.
- `wrangler.jsonc` has the settings, including the schedule.

| When (UTC) | What Cloudflare does |
| --- | --- |
| Every 30 minutes | Refreshes poe.ninja, and the weekly sources when they are due |
| Every day at 9:10 | Saves a copy of the database to the R2 bucket `poe-tools-backups`. Copies are kept for 30 days |

The first visit after a quiet spell waits a few seconds while the app starts.

## First time

You need Node.js 22 or newer and Docker Desktop running. Run the commands in the `cloudflare` folder.

1. **Neon.** Create a project with Postgres **17**, in a US East region. Copy its connection string with "Connection pooling"
   turned **off**. If you pick another region, change `LOCATION` in `wrangler.jsonc` to the
   [closest hint](https://developers.cloudflare.com/durable-objects/reference/data-location/).
2. **Copy your local database** (optional). Do this before the first deploy, while Neon is empty. In the repository folder:

   ```bash
   docker compose exec db pg_dump -U postgres -Fc -f /tmp/poetools.dump poetools
   docker compose exec db pg_restore --no-owner --no-privileges -d "NEON_CONNECTION_STRING" /tmp/poetools.dump
   ```

3. **Cloudflare.** Turn on the Workers Paid plan ($5 a month) and R2 in the dashboard. Then:

   ```bash
   npm install
   npx wrangler login
   npx wrangler r2 bucket create poe-tools-backups
   ```

4. **Secrets.** Each command asks for the value. If it asks whether to create the Worker, say yes.

   ```bash
   npx wrangler secret put DATABASE_URL      # the Neon connection string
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
- **Try it locally:** put the four secrets in `cloudflare/.dev.vars` (never commit it) and run `npm run dev`. For everyday work,
  `docker compose up` is still simpler.
- **Restore a backup:** download it from the bucket, then
  `pg_restore --clean --if-exists --no-owner --no-privileges -d "NEON_CONNECTION_STRING" FILE`, with pg_restore 17 or newer.

## What grows with visitors

- **Neon** sleeps after 5 minutes without a query. The refreshes alone keep it well within the free plan's 100 compute hours. Visits
  around the clock would not: always on is about 180 a month, roughly $20 on the paid plan. The free plan also stops at 1 GB. Price
  history is what fills it; lower `HISTORY_FULL_DAYS` if it gets close.
- **The container** is billed for memory while it runs, at most about $7 a month on top of the plan, and for the CPU it uses.
- **Only one copy** of the app may run: the login limit and the remembered answers are in its memory.
