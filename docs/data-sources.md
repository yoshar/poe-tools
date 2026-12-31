# Data sources

Every source of data the site uses, what it feeds, and how far to trust it. Whether each one was refreshed is on the site's
`/refreshes` page. Checked on 2026-12-25; update this file when a source changes.

All live prices come from poe.ninja. Everything else is game data from the PoE Wiki, the game files or a person. The weakest
numbers are the Kingsmarch drop weights, which rest on player samples and a few guesses.

## How often

| Source | Refresh |
| --- | --- |
| poe.ninja | Every 30 minutes. Its own prices change about every 15 |
| PoE Wiki | Weekly, and when a league starts |
| poedb | Weekly, and when a league starts |
| wraeclast.cards | Weekly, and when a league starts |
| RePoE and exile-leveling | By hand, each league |
| Admin and the numbers in the code | By hand, each league |

The [league start checklist](league-start.md) covers the ones done by hand.

## Every source

| Source | What it feeds | How it gets in | Reliability |
| --- | --- | --- | --- |
| [poe.ninja](https://poe.ninja/docs/api) | Every price, the divine rate, the current league, item icons, most tooltips | API, every 30 minutes | Good. Thinly traded items are flagged |
| [PoE Wiki item table](https://www.poewiki.net/wiki/Path_of_Exile_Wiki:Data_query_API) | Garish Power jewels, base types and classes of T0 uniques, runegraft and tattoo ports and effects | API, weekly | Good |
| PoE Wiki page text | Which uniques are T0, Kingsmarch drop weights | Same API, weekly | Mixed. Written by players, from testing rather than game files |
| [RePoE](https://repoe-fork.github.io/) | Gem experience, max levels, tooltips | `python -m app.update_gem_data`, run by hand | Good. Exported from the game files |
| [exile-leveling](https://github.com/HeartofPhos/exile-leveling) | Which gems vendors sell | Same script | Good |
| Numbers in the code | Kingsmarch limits, values, gear and risk; some gem rules | By hand | Matched the wiki when checked. Most are compared weekly |
| Admin | Edits to any list, gem corruption odds | By hand | Kept when the wiki updates |

## Weak or stale data

Ordered by how much each could change what a page says.

| Data | Problem | What would fix it |
| --- | --- | --- |
| Runegraft drop weights | A [sample of 30,333 runegrafts](https://www.reddit.com/r/pathofexile/comments/1rz0vxq/runegrafts_weight_from_30333_runes_328_updated/) from 3.28. They decide which Kalguuran port looks best | A newer sample |
| Garish Power odds | All 14 jewels are treated as equally likely, as Yosha decided. The wiki's [tier guide](https://www.poewiki.net/wiki/Guide:Analysis_of_unique_item_tiers) says the odds of cards like this are not generally known | A sample of real turn-ins |
| Runegraft of the Angler (0.5) and the three Journey tattoos (0.1) | Guessed weights. The wiki only says they are much rarer | A sample that includes them |
| Tattoo drop weights | From [60,000 vendored tattoos](https://www.reddit.com/r/pathofexile/comments/1mg8ozd/results_from_vendoring_60000_tattoos/), which gives odds within a tribe. Tribes are assumed equally likely | A sample of shipments |
| Tattoos with no poe.ninja price | They count as 0. Four on 2026-12-25 | Nothing; the page marks them |
| Shipment losses at Kalguur and Moti Aro | The wiki lists what can go wrong but not how often, so each is assumed equally likely. Costs about 7% of the value | A sample |
| Gem data file | Only as new as the last time someone ran the script | `/refreshes` warns when it's older than the league |

## What the wiki's API covers

The API has data tables for items, but not for drop tiers, drop weights or odds. Those exist only as text on wiki pages,
which the same API returns. A rewritten page can break that until the code is adjusted; `/refreshes` then shows a failure.

| Data | Read from | What the site does |
| --- | --- | --- |
| Unique jewels that drop anywhere | Item table | Updates weekly |
| Base types and classes of T0 uniques | Item table | Updates weekly |
| Runegraft and tattoo ports and effects | Item table | Updates weekly |
| Which uniques are T0 | [Unique tier guide](https://www.poewiki.net/wiki/Guide:Analysis_of_unique_item_tiers) | Updates weekly |
| Runegraft and tattoo weights | [Runegraft](https://www.poewiki.net/wiki/Runegraft), [Tattoo](https://www.poewiki.net/wiki/Tattoo) | Updates weekly |
| Shipment limits, crop and ore values | [Kingsmarch](https://www.poewiki.net/wiki/Kingsmarch) | Compares weekly |
| Gem corruption odds | [Doryani's Institute](https://www.poewiki.net/wiki/Doryani%27s_Institute), [Vaal Orb](https://www.poewiki.net/wiki/Vaal_Orb) | Compares weekly |
| Gear per crop, risk, quota uniques, currency caps | Kingsmarch | Not checked automatically |

Only what changed on the wiki is applied, so edits in Admin stay. A list that suddenly shrinks by more than 30% is left alone.
A new league makes the wiki due at once. The wiki's firewall refuses some data centers, so a hosted copy of the site may
not get through and would keep its last good data.

## By tool

| Tool | Data | Source |
| --- | --- | --- |
| Every page | League, divine rate, icons, unique tooltips | poe.ninja; icon images load from the game's image server |
| Garish Power | Card and jewel prices | poe.ninja; the card price can be overridden |
| Garish Power | The 14 possible jewels | PoE Wiki item table |
| Garish Power | 4 cards per set | In the code; the wiki agrees |
| T0 Uniques | Prices | poe.ninja |
| T0 Uniques | The list | PoE Wiki tier guide |
| T0 Uniques | Notes on single items | By hand |
| Kingsmarch | Runegraft, tattoo and quota unique prices | poe.ninja |
| Kingsmarch | Port pools and effects | PoE Wiki item table |
| Kingsmarch | Drop weights | PoE Wiki Runegraft and Tattoo pages, plus the guesses above |
| Kingsmarch | Drops per shipment, crop and ore values, gear, risk, rules of thumb | In the code, from the PoE Wiki Kingsmarch page |
| Gem Corruption | Gem, Vaal Orb, Gemcutter's Prism and temple prices | poe.ninja |
| Gem Corruption | Vaal Orb and Lapidary Lens odds | PoE Wiki, editable in Admin |
| Gem Corruption | Gems whose quality only adds experience | Yosha, editable in Admin |
| Gem Corruption | Vaal gems with odd names | By hand, matched against poe.ninja |
| Gem Leveling | Prices and how many observations back them | poe.ninja |
| Gem Leveling | Experience and max level | RePoE |
| Gem Leveling | Vendor gems | exile-leveling |
| Gem Leveling | 20% quality halving the experience needed | By hand |

The cutoffs for calling a price weak, such as under 10 listings, are the site's own choices.

## Best Map to Scry

| Source | What it feeds | How it gets in | Watch for |
| --- | --- | --- | --- |
| [poedb](https://poedb.tw/us/Divination_Cards#Areas) | Maps, the cards in each, stack sizes, rewards | Web page, weekly; editable in Admin | No API, so a redesign can break the reader |
| [wraeclast.cards](https://wraeclast.cards) by [Navali Creations](https://github.com/navali-creations/wraeclast-cards) | Card drop weights, from stacked decks, all leagues together | Public but undocumented files, weekly | The files can change without notice |
| poe.ninja | Card and currency prices | API, every 30 minutes | Thinly traded cards |
| Game's image server (`web.poecdn.com`) | Card pictures | Loaded by the browser | 8 cards have none, their file names are unknown |
| Yosha | Assumed weights for cards without data, now Damnation 1 and Fire Of Unknown Origin 10 | Admin | Recheck each league |
| Yosha | Currency cards are priced from their reward, mirror cards from the market | In the code | Recheck each league |

How weights are worked out: stacked decks give rare cards more often than their real weight, so weight = 121,400 x (card's
share / Rain of Chaos's share) ^ 1.5. That matches wraeclast.cards' own estimates. A card reweighted this league uses only
this league's decks. Cards with the boss tag never come from stacked decks, so they have no weight and aren't counted,
unless Admin gives them an assumed one. That a card drops as often whatever else is in the map is an assumption no source confirms.
