"""The shared item component (app/items.py + templates/_items.html) that every tool uses."""
from app.items import item_view, wiki_url
from app.models import ItemPrice
from app.templating import templates


def test_wiki_url_keeps_apostrophes_and_underscores():
    assert wiki_url("Lioneye's Fall") == "https://www.poewiki.net/wiki/Lioneye's_Fall"
    assert wiki_url("Might of the Meek") == "https://www.poewiki.net/wiki/Might_of_the_Meek"


def test_item_view_without_price_row():
    v = item_view("Witchbane", "Cobalt Jewel")
    assert v == {"name": "Witchbane", "base_type": "Cobalt Jewel", "icon": None,
                 "wiki_url": "https://www.poewiki.net/wiki/Witchbane", "details": None}


def test_item_link_macro_renders_tooltip_data_safely():
    row = ItemPrice(name="Bad <b>Name</b>", base_type="Crimson Jewel", icon="https://x/i.png",
                    details={"explicit": ['Says "hi" & <script>'], "flavour": ""})
    tmpl = templates.env.from_string('{% from "_items.html" import item_link %}{{ item_link(item, ["Only 3 listings"]) }}')
    html = tmpl.render(item=item_view(row.name, row=row))
    assert 'class="item-link"' in html and 'data-item="' in html
    assert "<script>" not in html and "<b>Name</b>" not in html
    assert 'class="warn-badge"' in html and "Only 3 listings" in html
    assert 'src="https://x/i.png"' in html
