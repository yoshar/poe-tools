# PoE Tools

Path of Exile (PoE1) analysis pages that update themselves from [poe.ninja](https://poe.ninja/docs/api) prices.

**Tools**
- **The Garish Power**: is turning in 4 cards for a random unique jewel worth more than selling them? Every
  outcome is equally likely, so the value of a turn-in is the plain average of the jewel prices. The card price
  defaults to poe.ninja and can be overridden on the page. Weak prices (fewer than 10 listings, or at the 1c
  floor) are flagged.
- **T0 Uniques**: the current price of every tier 0 unique (the rarest drop tier), in divines and chaos, with
  search and sortable columns. The list of T0s comes from the PoE Wiki's
  [analysis of unique item tiers](https://www.poewiki.net/wiki/Guide:Analysis_of_unique_item_tiers) and is
  updated from it every week. Only plain copies are priced (no Foulborn, corrupted, 5L/6L or
  foil lines); variants such as Mageblood's flask count get one row each.
- **Kingsmarch Shipping**: which port to ship to for a given shipment value, priced from poe.ninja's Tattoo and
  Runegraft exchange. Runegraft/tattoo count depends only on raw shipment value (about 1 runegraft per 400k, max 100;
  1 tattoo per 100k, max 40), so the page compares each port's expected, typical (median of simulated shipments) and
  good-day value, then shows each port's pool (drop chance, price, share of value), its crop gear and quota uniques,
  and a table of what every crop, ore and bar gets you at every port. The port pools and drop weights are game data
  kept per patch in `/admin` (from the PoE Wiki's Runegraft and Tattoo pages); the port, crop and ore tables live in
  `app/tools/kingsmarch.py`.
- **Gem Corruption**: the average profit of hitting a max-level gem with a Vaal Orb, and then with a Lapidary Lens
  (Doryani's Institute), for every gem poe.ninja lists. Ranks what is worth corrupting, shows every result with its
  chance and price for one gem. The odds are game data you maintain per patch in `/admin`.
- **Gem Leveling**: which gems gain the most from level 1 to max level, before quality or corruption, per 100 million
  experience. Marks weak markets (few observations behind the price) apart from gems that are just rare, and can show
  only gems that vendors sell.
- **Best Map to Scry**: which map's divination cards are worth the most to put on another map with a Scrying Orb.
  Ranks normal Atlas maps by drop weight x price of their own cards, with a price cutoff. Drop weights come from the
  stacked deck data of [wraeclast.cards](https://wraeclast.cards)
  ([Navali Creations](https://github.com/navali-creations/wraeclast-cards)), all leagues added together; a card that was
  clearly reweighted or disabled in the running league uses only that league. Boss-tagged cards have no stacked
  deck data and are left out, except those given an assumed weight in `/admin`. Cards that give a
  fixed amount of a currency are priced from that currency, except mirrors and mirror shards. Card pictures come
  from the game's image server (`app/card_art.py`). Maps and their cards come from
  [poedb](https://poedb.tw/us/Divination_Cards#Areas) and can be edited in `/admin`.

## Documents

- [League start checklist](docs/league-start.md): what to run through when a new league starts.
- [Data sources](docs/data-sources.md): every source, what it feeds, and which data is weak.

Whether each refresh happened is on the site's **/refreshes** page. When one fails, is late, or finds something for you
to check, a warning shows in the header of every page. Logged in to Admin, you can refresh each source, or all of them, there.

## How it works

- **FastAPI + SQLite.** Hosted, the database is Cloudflare D1, which is SQLite too. One web process; a background job fetches poe.ninja every 30 minutes for the
  **current challenge league only** (the first league poe.ninja lists): Currency and Divination Card exchange,
  the Unique Weapon, Armour, Accessory, Flask and Jewel overviews, Skill Gems and Temples, and the Tattoo and
  Runegraft exchange. Standard and Hardcore are not fetched. The divine rate in the nav bar comes from the
  Currency exchange; clicking it refreshes it (at most once every 5 minutes, matching poe.ninja's cache).
- **League changes.** When poe.ninja starts listing a new league first, it becomes current automatically. Game data
  follows: if you already made a patch with the new league's name (for example from the patch notes before
  launch), that patch becomes current; otherwise the previous patch is copied under the league's name and marked
  "needs review" in `/admin`.
- **Current prices** live in `item_prices`; **history** in `price_history` (hourly for 7 days, then one point per
  day; gems are left out because there are thousands of lines).
- **Game data you maintain** (Garish Power outcomes, the T0 unique list, the Kingsmarch port pools and the gem
  corruption odds and the scry maps) is grouped into **patches**. At the
  start of a league, open `/admin`, start a new patch (it copies the current one), and change what the patch notes
  changed. The patch page shows what changed since the previous patch, and lists can be exported/imported as CSV.

- **PoE Wiki data** comes through its [data query API](https://www.poewiki.net/wiki/Path_of_Exile_Wiki:Data_query_API)
  (`app/wiki.py`). Once a week, the current patch's Garish Power jewels, T0 uniques and Kingsmarch pools are updated with
  whatever changed on the wiki. Anything you edited, added or removed in `/admin` stays as you left it. The Kingsmarch
  shipment values and the gem corruption odds are compared with the wiki, and differences are listed on `/refreshes` and in `/admin`, where
  you can also start an update by hand. The wiki's firewall refuses some data centers, so a hosted copy may not get through.
- **Weekly sources.** poedb (maps and cards) and wraeclast.cards (stacked deck counts) are each read once a week by
  `app/scry_sources.py`, or at once with the button on the patch's scry map page in `/admin`. A failed read keeps the
  old data, shows on `/refreshes`, and is retried after 6 hours. A map you edited keeps your version until poedb changes that map.
  A new database starts from the poedb snapshot in `app/data/scry_maps.json` (`python -m app.update_scry_data` rebuilds it).
- **Gem data** poe.ninja doesn't have (experience, max levels, tooltips, which gems vendors sell) is in
  `app/data/gems.json`. It comes from the game files, by way of RePoE and exile-leveling. Run
  `python -m app.update_gem_data` when a patch adds or changes gems; gems missing from it show no experience or tooltip.

## Building a new tool page

Show items with the shared component so every page gets the same icon, wiki link and PoE-style hover tooltip:

- **Server:** `app/items.py` `item_view(name, base_type, row)` turns an `ItemPrice` row into the item data.
- **Browser:** `Items.link(item, { warnings })` from `static/items.js`, or in a template
  `{% from "_items.html" import item_link %}{{ item_link(item, warnings) }}`.
- **Search with suggestions:** `Picker.create(input, { onPick })` from `static/picker.js`, as on Gem Corruption.
- **Automatic refreshes:** write a `FetchLog` entry per run and add the source to `REFRESHES` in `app/refreshes.py`, so
  `/refreshes` and the header warning cover it. Add it to `docs/data-sources.md` too.
- `base.html` loads `items.js` on every page, so any element with a `data-item` attribute gets the tooltip
  automatically; there's no per-page setup.

## Run locally with Docker (the standard way to test)

Needs Docker Desktop running.

```bash
docker compose up -d --build                  # start the app, then open http://localhost:8000
docker compose logs -f web                    # watch the app (Ctrl+C stops watching, not the app)
docker compose run --rm web python -m pytest  # run the tests, on a database of their own
docker compose down                           # stop; the database is kept
docker compose down -v                        # DELETES the local database and all price history; avoid
```

Migrations run on start, the Garish Power list is seeded into an empty database, and poe.ninja is fetched right
away and then every 30 minutes. `/admin` password is `admin` (set `ADMIN_PASSWORD` to change it). Edits under
`app/`, `alembic/` and `tests/` are picked up without a rebuild (the app reloads itself); after changing
`requirements*.txt` run `up -d --build` again. The database is a SQLite file, `/data/poetools.db` in the container.

### Copy your old database

Until January 2027 the app used Postgres. To bring that data over, once, before you use the new version:

```bash
docker compose build
docker compose stop web
docker compose --profile old-db up -d --wait db
docker compose run --rm web python -m app.copy_data from-postgres
docker compose up -d
docker compose --profile old-db stop db
```

This replaces what is in the SQLite database and only reads from the old one, which stays in the `pgdata` volume.

## Run locally without Docker

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export ADMIN_PASSWORD=dev LOCAL_DEV=1
alembic upgrade head
uvicorn app.main:app --reload
```

Tests: `python -m pytest`. With `TEST_D1=1` they run against a stand-in for Cloudflare D1 with its limits.

After changing `app/models.py`, create a migration: `alembic revision --autogenerate -m "what changed"`.

## Settings (environment variables)

| Name | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///poetools.db` | A SQLite file (`sqlite:////data/poetools.db`), or `sqlite+d1://d1.internal` on Cloudflare |
| `SECRET_KEY` | dev value | Signs the admin login cookie. With Admin on, the app won't start without a random one of 32+ characters |
| `ADMIN_PASSWORD` | unset | Password for `/admin`, 12+ characters. Admin is off when unset. |
| `LOCAL_DEV` | false | Allows weak secrets and logging in over plain HTTP. Only for your own computer |
| `REFRESH_TOKEN` | unset | Lets the host's scheduler call `/internal/refresh`, which is off when unset |
| `CLIENT_IP_HEADER` | unset | Header the proxy in front puts the visitor's address in, for the login limit |
| `NINJA_USER_AGENT` | `poe-tools/0.1 (...)` | poe.ninja asks for a descriptive User-Agent; add a contact URL |
| `SOURCE_USER_AGENT` | `poe-tools/0.1 (...)` | Sent to poedb and wraeclast.cards |
| `FETCH_INTERVAL_MINUTES` | 30 | How often to pull poe.ninja (its PoE1 data changes about every 15 min) |
| `WIKI_INTERVAL_DAYS` | 7 | How often to update from the PoE Wiki |
| `RUN_SCHEDULER` | true | Turn off the background fetches (tests do) |
| `LOW_LISTING_THRESHOLD` | 10 | Fewer listings than this marks a price as weak |
| `PRICE_FLOOR_CHAOS` | 1 | Prices at or below this are flagged as at the floor |
| `LOW_CARD_VOLUME_CHAOS` | 500 | Card trade volume below this flags the ninja card price |
| `LOW_EXCHANGE_VOLUME_CHAOS` | 1000 | Daily trade volume below this flags a tattoo or runegraft price |
| `HISTORY_FULL_DAYS` | 7 | Days of hourly price history to keep before thinning to daily |

## Hosting

The site is set up for Cloudflare, with its D1 database: see [docs/hosting.md](docs/hosting.md).

Any host that runs a Dockerfile works too (`railway.json` is for Railway). Give it a disk that outlives deploys and
point `DATABASE_URL` at a file there, set `SECRET_KEY` and `ADMIN_PASSWORD`, and keep it at one worker/replica: the price fetch runs inside the web process.
