"""Plain pages opened from a link in an ordinary phone browser, without a Telegram login: the courier page and the
creator page. Every value put into a page must be escaped by the caller."""

from aiohttp import web

from app.core.utils import esc

PAGE = """<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>{title}</title><style>
body{{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#faf7f2;color:#1f2328;max-width:560px}}
h1{{font-size:20px;margin:0 0 4px}} .muted{{color:#6b7280;font-size:14px}} .box{{background:#fff;border-radius:12px;
padding:14px;margin:12px 0;border:1px solid #e5e0d8}} .big{{font-size:22px;font-weight:700}} a.btn,button{{display:block;
width:100%;padding:14px;border-radius:12px;border:0;font-size:16px;text-align:center;text-decoration:none;
margin-top:10px;box-sizing:border-box}} .main{{background:#1d7a5a;color:#fff}} .alt{{background:#eef2ef;color:#1d7a5a}}
li{{margin:4px 0}} .row{{display:flex;justify-content:space-between;gap:12px;padding:6px 0}}</style></head>
<body>{body}</body></html>"""


def page(lang: str, title: str, body: str, status: int = 200) -> web.Response:
    return web.Response(text=PAGE.format(lang=lang, title=esc(title), body=body), content_type="text/html",
                        status=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
