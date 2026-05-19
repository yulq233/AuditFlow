import json
import pytest

from app.services.match import _extract_amount, _extract_date


def test_extract_amount_vat_invoice():
    assert _extract_amount({"total_with_tax": 113.0}, "增值税发票") == 113.0


def test_extract_amount_bank_receipt():
    assert _extract_amount({"amount": 50000.0}, "银行电子回单") == 50000.0


def test_extract_date_vat_invoice():
    assert _extract_date({"issue_date": "2026-05-18"}, "增值税发票") == "2026-05-18"


def test_extract_date_bank_receipt():
    assert _extract_date({"transaction_date": "2026-05-18 10:23:45"}, "银行电子回单") == "2026-05-18"
