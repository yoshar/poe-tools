# League start checklist

Copy this into an issue or print it, and tick things off as you go. Most data follows a new league by itself; this is
what still needs you. "Admin" is `/admin` on the site.

## When the patch notes are out

- [ ] Read the patch notes for changes to these, and write down what changed:
  - unique jewels, and what The Garish Power gives
  - Kingsmarch shipping: ports, rewards, crops, ores, risk
  - Vaal Orbs on gems, the Lapidary Lens and Doryani's Institute
  - Empower, Enhance, Enlighten and Eclipse, or any new gem whose quality only adds experience
  - divination cards and scrying

You don't need to make a patch in Admin ahead of time. If you do, name it exactly as poe.ninja will name the league. It
becomes the current patch at once, so the running league uses it too.

## Launch day

Do these once poe.ninja lists the new league.

- [ ] **The site has switched.** The header shows the new league's name. If it doesn't within an hour, look at
  `/refreshes`. The site follows whichever league poe.ninja lists first.
- [ ] **The game data was copied.** Admin shows a patch named after the league, tagged "current" and "needs review".
- [ ] **The wiki was read.** This happens by itself within 6 hours. To do it now, log in to Admin and press Refresh next to PoE Wiki
  on `/refreshes`. Then check the PoE Wiki section there.
- [ ] **Rebuild the gem data**, in the repository folder on your PC:

  ```bash
  docker compose exec web python -m app.update_gem_data
  docker compose restart web
  ```

  Then commit `app/data/gems.json` and `app/data/gems_built.json`. The files it reads are made by players from the game
  files, so new gems can take a few days to appear. Run it again if new gems have no experience on Gem Leveling.

## Go through the game data

Open the new patch in Admin. It shows what changed since the last league.

- [ ] **Garish Power jewels.** Any jewel added or removed?
- [ ] **T0 uniques.** The wiki needs time to work out new tiers; it added its 3.30 tiers on December 3. Look again after
  three weeks.
- [ ] **Kingsmarch pools.** Any runegraft or tattoo with weight 0 is new and has no weight on the wiki. It is left out until
  you set one. The weights are a player sample from 3.28, so look for a newer one.
- [ ] **Gem corruption rules.** The odds, and the list of gems whose quality only adds experience.
- [ ] Press "Mark as reviewed" on the patch. The warning in the header goes away.

## Numbers in the code

Only needed if the patch notes changed them. Ask Claude to change these.

| What | Where | Checked against the wiki every week |
| --- | --- | --- |
| Shipment limits, runegraft and tattoo caps, crop and ore values | `app/tools/kingsmarch.py` | Yes |
| Gear each crop gives, quota uniques, minimum risk, losses | `app/tools/kingsmarch.py` | No |
| Rules of thumb on the Kingsmarch page | `app/templates/kingsmarch.html` | No |
| Quality roll of 10, quality cap of 23% | `app/tools/gems.py` | No |
| Vaal gems with odd names, such as Vaal Impurity of Fire | `VAAL_NAMES` in `app/tools/gems.py` | No |
| Cards in a Garish Power set (4) | `app/tools/garish.py` | No |

## Best Map to Scry

- [ ] The maps and cards are read again by themselves within about an hour of the switch, then weekly. poedb usually has
  them before the patch. To read them now, press "Update from poedb and wraeclast.cards now" on the patch's scry map page
  in Admin.
- [ ] If `/refreshes` asks whether a new map can be scried, tick it on that page or remove it. Only normal Atlas maps can.
- [ ] Look over the maps and cards that changed since the last league. A map you edited keeps your version until poedb
  changes that map, so check your old edits still hold.
- [ ] Look over the assumed card weights at the top of that page. They carry over from the last league (Damnation 1 and
  Fire Of Unknown Origin 10 in Covens). New cards without data are listed there too.
- [ ] Cards for a Mirror of Kalandra or Mirror Shards keep their market price instead of the reward's value. Any new
  reward people gamble on? (`GAMBLED_REWARDS` in `app/tools/scry.py`)
- [ ] Cards for any other currency are priced from the reward. New currencies work by themselves once poe.ninja lists them.
- [ ] Rebuild the starting data for new databases: `docker compose exec web python -m app.update_scry_data`, then commit
  `app/data/scry_maps.json`.
- [ ] Hover the new cards. If one has no picture, its file name is unusual. (`EXCEPTIONS` in `app/card_art.py`)
- [ ] The new league has few stacked decks behind it at first, so a card reweighted this patch keeps its old weight until
  enough are opened. Check cards the patch notes mention.

## Look at every page

Do this after two or three days, when prices have settled.

- [ ] **Garish Power**: every jewel has a price.
- [ ] **T0 Uniques**: every unique has a price. "No poe.ninja price" can mean a renamed or removed item.
- [ ] **Kingsmarch**: the best port makes sense, and new runegrafts are in the pools.
- [ ] **Gem Corruption**: the Doryani's Institute price is filled in. If it's empty, poe.ninja may have renamed the temple.
- [ ] **Gem Leveling**: new gems show experience.
- [ ] **/refreshes**: everything says OK and there is no warning in the header.
