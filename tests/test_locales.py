"""Every bot language has every text, with the same {placeholders} and HTML tags as English: a missing placeholder
would make t() raise, a broken tag makes Telegram refuse the message. Plus choosing a new language in the chat."""

import asyncio
import json
import os
import re
from pathlib import Path

import pytest

LOCALES = Path(__file__).resolve().parents[1] / "app" / "locales"
PH = re.compile(r"\{\w+\}")
TAG = re.compile(r"</?(?:b|i|code|s)>")


def _load(lang):
    return json.loads((LOCALES / f"{lang}.json").read_text("utf-8"))


@pytest.mark.parametrize("lang", ["am", "om", "ti"])
def test_locale_complete_and_consistent(lang):
    from app.i18n import LANGS

    assert lang in LANGS
    en, other = _load("en"), _load(lang)
    assert [k for k in en if k not in other] == [], f"{lang} is missing texts"
    assert [k for k in other if k not in en and not k.startswith("_")] == [], f"{lang} has unknown texts"
    for k, v in en.items():
        assert sorted(PH.findall(v)) == sorted(PH.findall(other[k])), (lang, k)
        assert sorted(TAG.findall(v)) == sorted(TAG.findall(other[k])), (lang, k)


@pytest.mark.parametrize("lang", ["en", "am", "om", "ti"])
def test_no_typed_line_breaks(lang):
    """A typed backslash-n is shown literally by Telegram ("...ETB\\n💵 Cash..."); texts need real line breaks."""
    assert [k for k, v in _load(lang).items() if "\\n" in v] == []


def test_menu_buttons_mean_one_thing():
    """The bot matches menu buttons by their text, so one text may not mean two different buttons."""
    keys = ["menu_browse", "menu_cart", "menu_orders", "menu_sell", "menu_lang", "menu_app", "cancel", "skip_location"]
    meaning = {}
    for lang in ("en", "am", "om", "ti"):
        d = _load(lang)
        for k in keys:
            assert meaning.setdefault(d[k], k) == k, (lang, k, d[k])


URL = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_new_languages_in_chat():
    asyncio.run(_chat())


async def _chat():
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Shop, User
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        o = User(telegram_id=9601, name="O", language="en")
        s.add(o)
        await s.flush()
        shop = Shop(owner_id=o.id, slug="lang", name="Lang Shop", phone="+251911223344", city="A", status="active")
        s.add(shop)
        await s.flush()
        s.add(make_product(shop_id=shop.id, category_id=1, title="Shirt", price=100, stock=3))
        await s.commit()
    tg = Tg()
    try:
        await tg.say(9602, "/start shop_lang")
        kb = str(tg.last_markup(9602))
        assert all(n in kb for n in ("English", "አማርኛ", "Afaan Oromoo", "ትግርኛ"))
        await tg.press(9602, "Afaan Oromoo")
        assert "baga nagaan dhuftan" in " ".join(tg.texts(9602))
        assert "Faashinii fi Uffata" in str(tg.last_markup(9602))  # category names in Afaan Oromoo
        await tg.press(9602, "Oomishaalee hunda")
        await tg.press(9602, "Gaariitti dabali")
        await tg.say(9602, "🛒 Gaarii koo")  # the menu button in Afaan Oromoo works
        assert "Gaarii kee" in tg.last(9602) and "Shirt" in tg.last(9602)
        await tg.say(9603, "/start")
        await tg.press(9603, "ትግርኛ")
        await tg.say(9603, "🛍 ድኳናት")
        assert "ድኳን ምረጹ" in tg.last(9603)
    finally:
        await engine.dispose()
