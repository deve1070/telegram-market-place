"""/aitest (admin): runs the search-by-meaning trial; Cloudflare is replaced by fake vectors here, one direction per
kind of product (unrelated searches point nowhere), so every search finds its kind. Without credentials it says
what to set; others can't run it."""

import asyncio

from app.services import ai_trial, embeddings

ADMIN, OTHER = 9001, 9902  # ADMIN_IDS=9001 in conftest


def test_aitest(monkeypatch):
    asyncio.run(_run(monkeypatch))


async def _run(monkeypatch):
    from app.core.config import settings
    from tests.harness import Tg

    kinds = sorted({k for _t, k in ai_trial.PRODUCTS})
    kind_of = {**dict(ai_trial.PRODUCTS), **dict(ai_trial.SEARCHES)}

    async def fake_embed(texts, timeout=60):
        return embeddings._unit([[1.0 if k == kind_of.get(t) else 0.0 for k in kinds] for t in texts])

    tg = Tg()
    try:
        monkeypatch.setattr(settings, "cf_account_id", "")
        await tg.say(ADMIN, "/aitest")
        assert "Set CF_ACCOUNT_ID and CF_AI_TOKEN" in tg.last(ADMIN)

        monkeypatch.setattr(settings, "cf_account_id", "acc")
        monkeypatch.setattr(settings, "cf_ai_token", "tok")
        monkeypatch.setattr(embeddings, "embed", fake_embed)
        await tg.say(ADMIN, "/aitest")
        assert "right kind of product first in 20 of 20 searches" in tg.last(ADMIN)
        assert f"vectors of {len(kinds)} numbers" in tg.last(ADMIN)
        assert "weakest correct first result 1.00, best unrelated search 0.00" in tg.last(ADMIN)

        async def failing(texts, timeout=60):
            raise embeddings.EmbeddingError("Cloudflare answered 401: bad token")

        monkeypatch.setattr(embeddings, "embed", failing)
        await tg.say(ADMIN, "/aitest")
        assert tg.last(ADMIN) == "Trial failed: Cloudflare answered 401: bad token"

        before = len(tg.texts(OTHER))
        await tg.say(OTHER, "/aitest")
        assert not any("trial" in x.lower() for x in tg.texts(OTHER)[before:])
    finally:
        await tg.bot.session.close()
