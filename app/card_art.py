"""Pictures of divination cards, from the game's own image server.

The file name is the card's name in CamelCase. The exceptions below were found by checking every card on 2026-12-25;
8 have a picture under a name we couldn't work out. A card that fails to load just shows no picture.
"""
import re

ART_URL = "https://web.poecdn.com/image/divination-card/{}.png"
EXCEPTIONS: dict[str, str | None] = {
    "Alone in the Darkness": "AloneintheDarkness",
    "Arrogance of the Vaal": "ArroganceoftheVaal",
    "Assassin's Favour": "AssassinsFavor",
    "Atziri's Arsenal": "AtzirisArmory",
    "Boon of Justice": "BoonofJustice",
    "Boon of the First Ones": "BoonoftheFirstOnes",
    "Brother's Gift": "BrotherGift",
    "Darker Half": "TheDarkerHalf",
    "Destined to Crumble": "DestinedtoCrumble",
    "From Bone to Ashes": "FromBonesToAshes",
    "Prometheus' Armoury": "PrometheusArmory",
    "Reflection of the Heart": "TheReflectionOfTheHeart",
    "Shard of Fate": "ShardofFate",
    "Struck by Lightning": "StruckbyLightning",
    "The Garish Power": "GarishPower",
    "The Lord of Celebration": "TheLordofCelebration",
    "The Opulent": "TheOpulecent",
    "The Price of Protection": "ThePriceofProtection",
    "The Progeny of Lunaris": "TheProgenyofLunaris",
    "The Rite of Elements": "TheRiteofElements",
    "The Standoff": "TheStandOff",
    "The Tumbleweed": "TheTumbleWeed",
    "Council of Cats": None,
    "Demigod's Wager": None,
    "Light and Truth": None,
    "Mawr Blaidd": None,
    "Rebirth": None,
    "Squandered Prosperity": None,
    "The Aspirant": None,
    "The Cartographer": None,
}


def card_art(name: str) -> str | None:
    if name in EXCEPTIONS:
        art = EXCEPTIONS[name]
    else:
        words = re.sub(r"[^A-Za-z0-9 ]", "", name.replace("-", " ")).split()
        art = "".join(w[0].upper() + w[1:] for w in words)
    return ART_URL.format(art) if art else None
