from __future__ import annotations

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.prompts import CLASSIFY_SYSTEM, CLASSIFY_SCHEMA, SPLIT_SYSTEM, SPLIT_SCHEMA, EXTRACT_SYSTEM
from app.models.registry import SchemaRegistry, PromptRegistry


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def seed_schemas(db: AsyncSession) -> None:
    """Seed schema_registry with document type schemas. Skip if already populated."""
    existing = await db.execute(select(SchemaRegistry).limit(1))
    if existing.scalar_one_or_none() is not None:
        return

    from app.ai.schemas import (
        VatInvoice, FlightItinerary, TrainTicket, BankReceipt,
        BankStatement, HotelInvoice, AccountingVoucher,
    )

    schemas = [
        ("vat_invoice", "增值税发票", VatInvoice),
        ("flight_itinerary", "航空运输电子客票行程单", FlightItinerary),
        ("train_ticket", "铁路电子客票", TrainTicket),
        ("bank_receipt", "银行电子回单", BankReceipt),
        ("bank_statement", "银行对账单", BankStatement),
        ("hotel_invoice", "住宿费发票", HotelInvoice),
        ("accounting_voucher", "记账凭证", AccountingVoucher),
    ]

    version = "1.0.0"
    for name, doc_type, model in schemas:
        schema_json = json.dumps(model.model_json_schema(), ensure_ascii=False)
        db.add(SchemaRegistry(
            schema_name=name,
            schema_version=version,
            schema_hash=f"sha256:{_sha256_hex(schema_json)}",
            schema_json=schema_json,
        ))

    await db.flush()


async def seed_prompts(db: AsyncSession) -> None:
    """Seed prompt_registry with AI prompts. Skip if already populated."""
    existing = await db.execute(select(PromptRegistry).limit(1))
    if existing.scalar_one_or_none() is not None:
        return

    prompts = [
        ("classify", "1.0.0", CLASSIFY_SYSTEM),
        ("split", "1.0.0", SPLIT_SYSTEM),
        ("extract", "1.0.0", EXTRACT_SYSTEM),
    ]

    for name, version, text in prompts:
        db.add(PromptRegistry(
            prompt_name=name,
            prompt_version=version,
            prompt_text=text,
        ))

    await db.flush()
