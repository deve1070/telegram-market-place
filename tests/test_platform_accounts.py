import logging

from app.core.config import settings
from app.services import plans


def test_reads_good_entries_and_reports_bad_ones():
    accounts, problems = plans.read_platform_accounts(
        "telebirr|0911223344|Abebe Kebede; telebir|0911|X; cbe|1000123456789; "
        "other|1000123456789|Abebe Kebede|Awash Bank; cbe|none|Abebe"
    )
    assert [(a.idx, a.provider, a.label) for a in accounts] == [
        (0, "telebirr", ""),
        (1, "other", "Awash Bank"),
    ]
    assert accounts[0].number == "251911223344"
    assert len(problems) == 3
    assert problems[0].startswith("entry 2: unknown provider 'telebir'")
    assert "entry 3 (cbe): needs provider|number|account holder name" in problems[1]
    assert "entry 5 (cbe): the number has no digits" in problems[2]


def test_startup_check_logs(monkeypatch, caplog):
    monkeypatch.setattr(settings, "platform_accounts", "telebir|0911223344|Abebe")
    with caplog.at_level(logging.WARNING):
        plans.check_platform_accounts()
    text = caplog.text
    assert "unknown provider 'telebir'" in text
    assert "no usable account" in text

    caplog.clear()
    monkeypatch.setattr(settings, "platform_accounts", "telebirr|0911223344|Abebe")
    with caplog.at_level(logging.WARNING):
        plans.check_platform_accounts()
    assert caplog.text == ""
