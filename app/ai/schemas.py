from __future__ import annotations

from pydantic import BaseModel, Field


# --- 增值税发票 ---
class InvoiceItem(BaseModel):
    name: str | None = None
    spec: str | None = None
    unit: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None
    tax_rate: float | None = None
    tax_amount: float | None = None


class InvoiceBuyer(BaseModel):
    name: str | None = None
    tax_id: str | None = None
    address: str | None = None
    bank: str | None = None


class InvoiceSeller(BaseModel):
    name: str | None = None
    tax_id: str | None = None
    address: str | None = None
    bank: str | None = None


class VatInvoice(BaseModel):
    invoice_type: str = "增值税专用发票"
    invoice_code: str | None = None
    invoice_number: str | None = None
    issue_date: str | None = None
    check_code: str | None = None
    machine_code: str | None = None
    buyer: InvoiceBuyer | None = None
    seller: InvoiceSeller | None = None
    items: list[InvoiceItem] = []
    total_amount: float | None = None
    total_tax: float | None = None
    total_with_tax: float | None = None
    total_with_tax_cn: str | None = None
    remarks: str | None = None
    payee: str | None = None
    reviewer: str | None = None
    drawer: str | None = None


# --- 航空运输电子客票行程单 ---
class FlightItinerary(BaseModel):
    invoice_type: str = "航空运输电子客票行程单"
    document_number: str | None = None
    passenger_name: str | None = None
    id_number: str | None = None
    issuing_date: str | None = None
    flight_date: str | None = None
    flight_no: str | None = None
    from_city: str | None = Field(None, alias="from")
    to_city: str | None = Field(None, alias="to")
    fare: float | None = None
    fuel_surcharge: float | None = None
    tax: float | None = None
    total_amount: float | None = None
    airline: str | None = None
    ticket_number: str | None = None
    endorsements: str | None = None


# --- 铁路电子客票 ---
class TrainTicket(BaseModel):
    invoice_type: str = "铁路电子客票"
    ticket_number: str | None = None
    passenger_name: str | None = None
    id_number: str | None = None
    train_no: str | None = None
    travel_date: str | None = None
    from_station: str | None = None
    to_station: str | None = None
    seat_class: str | None = None
    seat_number: str | None = None
    ticket_price: float | None = None
    total_amount: float | None = None
    sale_date: str | None = None
    serial_number: str | None = None


# --- 银行电子回单 ---
class BankReceipt(BaseModel):
    receipt_type: str = "银行电子回单"
    bank_name: str | None = None
    account_number: str | None = None
    account_name: str | None = None
    opposite_account: str | None = None
    opposite_name: str | None = None
    transaction_date: str | None = None
    currency: str | None = None
    amount: float | None = None
    direction: str | None = None
    balance: float | None = None
    summary: str | None = None
    reference_no: str | None = None
    voucher_no: str | None = None
    remarks: str | None = None


# --- 银行对账单 ---
class BankTransaction(BaseModel):
    date: str | None = None
    voucher_no: str | None = None
    summary: str | None = None
    debit_amount: float = 0.0
    credit_amount: float = 0.0
    balance: float | None = None


class BankStatement(BaseModel):
    statement_type: str = "银行对账单"
    bank_name: str | None = None
    account_number: str | None = None
    account_name: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    opening_balance: float | None = None
    closing_balance: float | None = None
    transactions: list[BankTransaction] = []
    total_debit: float | None = None
    total_credit: float | None = None


# --- 住宿费发票 ---
class HotelInvoice(BaseModel):
    invoice_type: str = "住宿费发票"
    invoice_code: str | None = None
    invoice_number: str | None = None
    issue_date: str | None = None
    seller: InvoiceSeller | None = None
    items: list[InvoiceItem] = []
    total_with_tax: float | None = None


# --- 记账凭证 ---
class VoucherEntry(BaseModel):
    summary: str | None = None
    account_code: str | None = None
    account_name: str | None = None
    debit_amount: float = 0.0
    credit_amount: float = 0.0
    auxiliary_accounting: dict | None = None


class AccountingVoucher(BaseModel):
    voucher_type: str = "记账凭证"
    voucher_word: str | None = None
    voucher_number: str | None = None
    date: str | None = None
    attachments_count: int | None = None
    entries: list[VoucherEntry] = []
    total_debit: float | None = None
    total_credit: float | None = None
    maker: str | None = None
    reviewer: str | None = None
    poster: str | None = None
    status: str | None = None


# --- 统一提取结果包装 ---
class ExtractionResult(BaseModel):
    file_id: str
    instance_id: str
    file_name: str
    document_type: str
    schema_version: str
    schema_hash: str
    model_version: str
    prompt_version: str
    extracted_data: dict
    confidence: dict
    evidence_refs: list[dict] = []
    needs_review: bool = False


# Document type → Pydantic model mapping
DOCUMENT_SCHEMAS: dict[str, type[BaseModel]] = {
    "增值税发票": VatInvoice,
    "增值税专用发票": VatInvoice,
    "增值税普通发票": VatInvoice,
    "航空运输电子客票行程单": FlightItinerary,
    "铁路电子客票": TrainTicket,
    "住宿费发票": HotelInvoice,
    "银行电子回单": BankReceipt,
    "银行对账单": BankStatement,
    "记账凭证": AccountingVoucher,
}
