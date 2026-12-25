"""Shortened copies of what the PoE Wiki's API returned on 2026-12-25."""

T0_PAGE = """
=List of unique items by tier=
===Two Hand Swords===
{| class="sortable wikitable"
|+ Two Hand Swords
|-
! Unique !! 3.16 ~<br>3.18 !! 3.25 !! 3.27 ~<br>3.30 !! Notes
|-
| [[Doomsower]] || 2 || 3<sup>d</sup> || 3<sup>u</sup>
|-
| [[Rakiata's Dance]] || {{n/a}} || 0<sup>d</sup> || 0
|-
| [[The Sword of Ages]] ||  {{n/a}} || {{n/a}} || 0
|}

==Rings==
{| class="sortable wikitable"
|+ Rings
|-
! Unique !! 3.23 !! 3.30 !! Notes
|-
| [[Kalandra's Touch]] || 0 || 0
|-
| [[Once Rare]] || 0 || 1 || 0 in the past
<!--|-
| [[Doedre's Tongue]] || 0 || 0-->
|}

==Fishing Rods==
{| class="sortable wikitable"
|-
! Unique !! 3.25 !! Notes
|-
| [[Reefbane]] || 0-F<sup>d</sup>
|}
{| class="wikitable"
! Tier !! RegularValue
|-
| T0 || 0.005%
|}
"""

RUNEGRAFT_PAGE = """
{| class="wikitable sortable"
|+ Relative runegraft tiers
|-
! Tier 6 !! Tier 5 !! Tier 2 !! Tier 0
|-
! 30 !! 20 !! 2 !! ?
|-
! ~5.2% !! ~3.5% !! ~0.35% !! <0.1%
|-
| {{il|Runegraft of Blasphemy}} || {{il|Runegraft of the Fortress}} || {{il|Runegraft of Fury}} || {{il|Runegraft of the Angler}}
|-
| {{il|Runegraft of Quaffing}}
|}
{{il|Runegraft of Nothing}}
"""

TATTOO_PAGE = """
! Kitava
| {{il|Tattoo of the Kitava Rebel|name=Kitava<br>Rebel|large=true}}<br>2 || {{il|Tattoo of the Kitava Heart Eater|name=Kitava<br>Heart Eater|large=true}}<br>4 ||
"""

KINGSMARCH_PAGE = """
A minimum of 50,000 shipment value is required to ship, with a maximum of 50,000,000. Increasing the value
* Runegrafts have a linear chance to be rewarded based on raw shipment value, with breakpoints every ~400k value.
** There is a cap of 100 runegrafts per shipment at ~40m value
* Tattoos have a linear chance to be rewarded based on raw shipment value, with breakpoints every ~100k value.
** There is a cap of 40 tattoos per shipment at ~4m value
| Crimson Iron Ore<br>Crimson Iron Bar || 4<br>16 || Currency
| Orichalcum Ore<br>Orichalcum Bar || 5<br>22 || Currency
| Petrified Amber Ore<br>Petrified Amber Bar || 7<br>30 || Currency
| Bismuth Ore<br>Bismuth Bar || 12<br>50 || Currency
| Verisium Ore<br>Verisium Bar || 22<br>90 || Currency
| Wheat || 12 || Staves
| Corn || 15 || Claws
| Pumpkin || 18 || Swords
| Orgourd || 21  || Ward boots
| Blue Zanthimum || 24 || Rings
"""

INSTITUTE_PAGE = """
* 1) (25%) Change level - either +1 or -1 to gem level.
* 2) (25%) Change quality - anywhere from -10% to +10% quality.
* 3) (25%) Change to Vaal version - no change if gem does not have a Vaal version.
* 4) (25%) Destroy item
"""

VAAL_ORB_PAGE = """
===Gems===
Each effect has equal weight, meaning there is 1/4 chance on each possible effect.

===Flasks===
"""

PAGES = {
    "Guide:Analysis of unique item tiers": T0_PAGE,
    "Runegraft": RUNEGRAFT_PAGE,
    "Tattoo": TATTOO_PAGE,
    "Kingsmarch": KINGSMARCH_PAGE,
    "Doryani's Institute": INSTITUTE_PAGE,
    "Vaal Orb": VAAL_ORB_PAGE,
}

# (name, base item, class id, tags, description), as the items table has them.
JEWELS = [
    ("Ancestral Vision", "Viridian Jewel", "Jewel", "", ""),
    ("Lioneye&#039;s Fall", "Viridian Jewel", "Jewel", "", ""),
]
T0_ITEMS = [
    ("Kalandra&#039;s Touch", "Ring", "Ring", "", ""),
    ("Rakiata&#039;s Dance", "Engraved Greatsword", "Two Hand Sword", "", ""),
    ("Reefbane", "Fishing Rod", "FishingRod", "", ""),
    ("The Sword of Ages", "Exquisite Blade", "Two Hand Sword", "", ""),
]
KINGSMARCH_ITEMS = [
    ("Runegraft of Quaffing", "", "StackableCurrency", "dex_runegraft,currency,default",
     "Non-instant [[Mana]] Recovery from [[Flask|Flasks]] is also Recovered as [[Life]]&lt;br&gt;25% reduced [[Mana]] Recovery"),
    ("Runegraft of the Angler", "", "StackableCurrency", "str_runegraft,dex_runegraft,int_runegraft,currency,default", "x"),
    ("Runegraft of Newness", "", "StackableCurrency", "int_runegraft,currency,default", "x"),
    ("Tattoo of the Kitava Heart Eater", "", "StackableCurrency", "int_tattoo,currency,default", "x"),
    ("Tattoo of the Kitava Rebel", "", "StackableCurrency", "str_tattoo,currency,default",
     "10% chance to &lt;span class=&quot;keyword&quot;&gt;[[Avoid]]&lt;/span&gt; [[Bleeding]]"),
    ("Journey Tattoo of the Soul", "", "StackableCurrency", "int_tattoo,currency,default", "x"),
]
