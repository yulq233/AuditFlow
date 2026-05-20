from __future__ import annotations


def extract_amount(data: dict, doc_type: str) -> float:
    if doc_type in ("增值税发票", "增值税专用发票", "增值税普通发票", "住宿费发票"):
        return data.get("total_with_tax", 0) or 0
    if doc_type == "银行电子回单":
        return data.get("amount", 0) or 0
    if doc_type == "铁路电子客票":
        return data.get("total_amount", 0) or data.get("ticket_price", 0) or 0
    if doc_type == "航空运输电子客票行程单":
        return data.get("total_amount", 0) or 0
    if doc_type == "银行对账单":
        return 0
    return data.get("amount", 0) or data.get("total_with_tax", 0) or 0


def extract_date(data: dict, doc_type: str) -> str:
    if doc_type in ("增值税发票", "增值税专用发票", "增值税普通发票", "住宿费发票"):
        return data.get("issue_date", "") or ""
    if doc_type == "银行电子回单":
        return (data.get("transaction_date", "") or "")[:10]
    if doc_type == "铁路电子客票":
        return data.get("travel_date", "") or ""
    if doc_type == "航空运输电子客票行程单":
        return data.get("flight_date", "") or ""
    if doc_type == "银行对账单":
        return data.get("period_start", "") or ""
    return data.get("date", "") or ""
