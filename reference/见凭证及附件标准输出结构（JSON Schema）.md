```markdown
# AI抽凭助手：常见凭证及附件标准输出结构（JSON Schema）

本文档提供了增值税发票、差旅费发票、火车票、银行回单、对账单、记账凭证的标准JSON输出结构，可直接用于AI识别模板的定义与字段映射。

---

## 1. 增值税发票（增值税专用发票 / 普通发票）

```json
{
  "invoice_type": "增值税专用发票",
  "invoice_code": "发票代码",
  "invoice_number": "发票号码",
  "issue_date": "2026-05-18",
  "check_code": "校验码",
  "machine_code": "机器编号",
  "buyer": {
    "name": "购买方全称",
    "tax_id": "购买方纳税人识别号",
    "address": "购买方地址、电话",
    "bank": "购买方开户行及账号"
  },
  "seller": {
    "name": "销售方全称",
    "tax_id": "销售方纳税人识别号",
    "address": "销售方地址、电话",
    "bank": "销售方开户行及账号"
  },
  "items": [
    {
      "name": "货物或应税劳务、服务名称",
      "spec": "规格型号",
      "unit": "单位",
      "quantity": 1,
      "unit_price": 100.00,
      "amount": 100.00,
      "tax_rate": 0.13,
      "tax_amount": 13.00
    }
  ],
  "total_amount": 100.00,
  "total_tax": 13.00,
  "total_with_tax": 113.00,
  "total_with_tax_cn": "壹佰壹拾叁圆整",
  "remarks": "备注信息",
  "payee": "收款人",
  "reviewer": "复核人",
  "drawer": "开票人"
}
```

---

## 2. 差旅费发票

### 2.1 航空运输电子客票行程单

```json
{
  "invoice_type": "航空运输电子客票行程单",
  "document_number": "行程单号",
  "passenger_name": "旅客姓名",
  "id_number": "身份证号",
  "issuing_date": "填开日期",
  "flight_date": "航班日期",
  "flight_no": "CA1234",
  "from": "北京首都",
  "to": "上海虹桥",
  "fare": 800.00,
  "fuel_surcharge": 100.00,
  "tax": 0.00,
  "total_amount": 900.00,
  "airline": "中国国际航空",
  "ticket_number": "电子客票号",
  "endorsements": "签注信息"
}
```

### 2.2 住宿费发票（可基于增值税发票结构补充）

```json
{
  "invoice_type": "住宿费发票",
  "invoice_code": "...",
  "invoice_number": "...",
  "issue_date": "2026-05-17",
  "seller": {
    "name": "XX酒店"
  },
  "items": [
    {
      "name": "住宿费",
      "nights": 2,
      "unit_price": 300.00,
      "amount": 600.00,
      "tax_rate": 0.06
    }
  ],
  "total_with_tax": 636.00
}
```

---

## 3. 火车票（铁路电子客票/车票）

```json
{
  "invoice_type": "铁路电子客票",
  "ticket_number": "车票号",
  "passenger_name": "乘车人姓名",
  "id_number": "身份证号",
  "train_no": "G123",
  "travel_date": "2026-05-18",
  "from_station": "北京南",
  "to_station": "上海",
  "seat_class": "二等座",
  "seat_number": "05车12A",
  "ticket_price": 553.00,
  "total_amount": 553.00,
  "sale_date": "购票日期",
  "serial_number": "序列号"
}
```

---

## 4. 银行回单（电子回单）

```json
{
  "receipt_type": "银行电子回单",
  "bank_name": "中国工商银行",
  "account_number": "付款/收款账号（掩码）",
  "account_name": "户名",
  "opposite_account": "对方账号",
  "opposite_name": "对方户名",
  "transaction_date": "2026-05-18 10:23:45",
  "currency": "CNY",
  "amount": 50000.00,
  "direction": "付款",
  "balance": 120000.00,
  "summary": "货款",
  "reference_no": "电子回单号",
  "voucher_no": "凭证号",
  "remarks": "附言"
}
```

---

## 5. 对账单（银行对账单）

```json
{
  "statement_type": "银行对账单",
  "bank_name": "招商银行",
  "account_number": "6217****1234",
  "account_name": "公司名称",
  "period_start": "2026-05-01",
  "period_end": "2026-05-31",
  "opening_balance": 80000.00,
  "closing_balance": 95000.00,
  "transactions": [
    {
      "date": "2026-05-01",
      "voucher_no": "001",
      "summary": "转账收入",
      "debit_amount": 0.00,
      "credit_amount": 5000.00,
      "balance": 85000.00
    },
    {
      "date": "2026-05-02",
      "voucher_no": "002",
      "summary": "支付货款",
      "debit_amount": 10000.00,
      "credit_amount": 0.00,
      "balance": 75000.00
    }
  ],
  "total_debit": 15000.00,
  "total_credit": 30000.00
}
```

---

## 6. 记账凭证

```json
{
  "voucher_type": "记账凭证",
  "voucher_word": "记",
  "voucher_number": "00001",
  "date": "2026-05-18",
  "attachments_count": 3,
  "entries": [
    {
      "summary": "支付差旅费",
      "account_code": "5602001",
      "account_name": "管理费用-差旅费",
      "debit_amount": 1050.00,
      "credit_amount": 0.00,
      "auxiliary_accounting": {
        "department": "技术部",
        "project": "项目A",
        "personal": "张三"
      }
    },
    {
      "summary": "支付差旅费",
      "account_code": "1001001",
      "account_name": "银行存款-工行",
      "debit_amount": 0.00,
      "credit_amount": 1050.00,
      "auxiliary_accounting": {}
    }
  ],
  "total_debit": 1050.00,
  "total_credit": 1050.00,
  "maker": "制单人",
  "reviewer": "审核人",
  "poster": "记账人",
  "status": "已审核"
}
```

> **说明**：以上结构可根据实际业务需要灵活扩展字段，建议在AI识别时为每个字段添加置信度标记，便于后续校验与人工复核。
```