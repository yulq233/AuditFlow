# 任务页面改进设计

## 一、概述

对新建任务页、任务列表页、任务详情页进行交互和功能改进，提升用户体验。

## 二、新建任务页

### 2.1 交互流程

三段式交互：

1. **初始态** — 页面仅显示"新建抽凭任务"按钮
2. **表单态** — 点击按钮展开表单（基本信息 + 文件上传 + 创建并处理）
3. **追踪态** — 提交后展示可折叠的"任务执行追踪"卡片，支持关闭后再创建新任务

### 2.2 表单内容

- 基本信息：任务名称、被审计单位、期间、抽凭编号
- 文件上传：凭证文件（多选，支持 pdf/png/jpg/jpeg/webp/xlsx/xls/csv）、附件文件（多选，相同类型）
- 提交按钮："创建并处理"

### 2.3 提交后行为

- 表单提交成功后，页面出现提示：`✅ 已开启异步抽样，可跳转至任务详情页查询详细任务进度`
- 下方出现可折叠的"任务执行追踪"卡片（`st.expander`，默认展开）
- 卡片右上角有"关闭"按钮，关闭后卡片消失，页面回到初始态（仅显示"新建抽凭任务"按钮），可再次创建新任务

### 2.4 任务执行追踪卡片

按固定阶段顺序排列，每个阶段显示状态图标（✅已完成 / 🔄进行中 / ⏳未开始 / ❌失败）：

| 顺序 | 阶段 | 展示内容 |
|------|------|---------|
| 1 | 任务创建 | 异步抽样提示 |
| 2 | 文件上传 | 已接收文件统计 |
| 3 | AI 识别 - 凭证识别 | 全部识别后渲染凭证基本信息表（每页10条，可展开查看分录） |
| 4 | AI 识别 - 附件识别 | 逐一追加附件信息列表（每页3条） |
| 5 | 匹配关系 | 匹配成功 N 条 / 失败 M 条 |
| 6 | 规则校验 | 通过 / 警告 / 失败 数量 |
| 7 | 风险分析 | 风险等级 |
| 8 | 底稿生成（completed/needs_review 后显示） | 下载 PDF、下载 Word、查看详情 |

### 2.5 自动轮询

前端使用 `st.rerun` 自动轮询刷新任务状态，无需用户手动点击刷新。

### 2.6 凭证基本信息表

数据来源：VoucherInstance + VoucherLine API

**表头（凭证头信息）：**

| 列 | 字段 |
|----|------|
| 凭证编号 | voucher_no |
| 凭证日期 | voucher_date |
| 借方合计 | total_debit |
| 贷方合计 | total_credit |
| 附件张数 | attachments_count |
| 制单人 | maker |

**展开明细：**

| 摘要 | 科目编码 | 科目名称 | 借方金额 | 贷方金额 | 交易对方 |
|------|---------|---------|---------|---------|---------|

每页最多 10 条记录，支持分页导航。

### 2.7 附件信息列表

数据来源：DocumentInstance + Extraction API，按识别进度逐一追加

**表头：**

| 列 | 说明 |
|----|------|
| 附件名称 | 文件名 |
| 页数 | 文档页数 |
| 识别内容 | 根据类型展示关键字段 |

**识别内容展示规则：**

| 文档类型 | 展示字段 |
|---------|---------|
| 增值税发票 | `发票号码`, `total_with_tax`, `seller.name` |
| 银行电子回单 | `opposite_name`, `amount`, `summary` |
| 住宿费发票 | `seller.name`, `total_with_tax` |
| 其他 | 文档类型 + 摘要 |

- 每识别完成一个附件，列表追加一行
- 超过 3 行后自动分页（每页 3 条）

## 三、任务列表页

### 3.1 删除功能

- 每条数据最后增加"删除"按钮
- 点击弹出确认对话框
- 确认后调用软删除 API（标记 `deleted_at` 时间戳）
- 查询列表自动过滤已软删除的记录

### 3.2 时间格式化

- API 返回的 UTC 时间 +8 小时转换为北京时间
- 格式：`YYYY-MM-DD HH:mm:ss`

## 四、任务详情页

### 4.1 导航调整

- 从 `st.navigation()` 中移除 `detail.py` 的注册
- 仅保留从任务列表每行"查看详情"按钮跳转

### 4.2 内容同步

- 沿用新建任务页的阶段顺序和展示方式
- 展示完整的凭证基本信息表 + 附件信息列表（全量数据，非渐进式）
- 匹配关系显示成功/失败数量
- 所有阶段完成后显示底稿下载按钮

## 五、规则校验配置化

### 5.1 现状

当前规则硬编码在 `app/services/rules.py` 中，共 9 条确定性规则 + 2 条实例级规则。规则 ID 使用中英文混合命名，无法按凭证类型区分规则集。

### 5.2 架构设计

三层架构：

1. **规则配置层** — YAML 配置文件，定义规则集（按凭证类型分组）、规则元数据（ID/名称/严重级别/说明/参数/开关）
2. **规则注册层** — `RuleRegistry`，加载配置，注册规则实现，按凭证类型和用户选择过滤规则
3. **规则实现层** — 每个规则独立的 Python 文件，实现 `Rule` 抽象接口

### 5.3 配置文件结构

`app/rules/rules-config.yaml`：

```yaml
rule_sets:
  accounting_voucher:
    display_name: "记账凭证校验规则"
    applies_to: ["记账凭证"]
    rules:
      - id: balance_check
        display_name: "Balance Check"
        description: "借贷平衡校验"
        severity: high
        default_enabled: true
        params:
          tolerance: 0.01

      - id: duplicate_detection
        display_name: "Duplicate Detection"
        description: "重复单据检测"
        severity: high
        default_enabled: true

      - id: amount_consistency
        display_name: "Amount Consistency"
        description: "凭证金额与附件金额一致性"
        severity: medium
        default_enabled: true

      - id: attachment_count
        display_name: "Attachment Count"
        description: "附件张数校验"
        severity: medium
        default_enabled: true

      - id: match_integrity
        display_name: "Match Integrity"
        description: "凭证行匹配完整性"
        severity: low
        default_enabled: true

      - id: date_reasonableness
        display_name: "Date Reasonableness"
        description: "日期合理性校验"
        severity: medium
        default_enabled: true
        params:
          max_days_diff: 365

      - id: field_completeness
        display_name: "Field Completeness"
        description: "关键字段完整性校验"
        severity: low
        default_enabled: true

      - id: amount_reasonableness
        display_name: "Amount Reasonableness"
        description: "金额合理性校验"
        severity: medium
        default_enabled: true
        params:
          single_invoice_limit: 1000000

      - id: counterparty_consistency
        display_name: "Counterparty Consistency"
        description: "交易对手一致性校验"
        severity: medium
        default_enabled: true

      - id: header_completeness
        display_name: "Header Completeness"
        description: "凭证头字段完整性(实例级)"
        severity: medium
        default_enabled: true
```

### 5.4 用户选择界面

在新建任务表单中增加"选择校验规则"区域，默认全选：

```
□ 选择校验规则
  ┌──────────────────────────────────┐
  │ ☑ 记账凭证校验规则(全部)         │
  │    ├ ☑ Balance Check            │
  │    ├ ☑ Duplicate Detection      │
  │    ├ ☑ Amount Consistency       │
  │    ├ ...                        │
  └──────────────────────────────────┘
```

选择的规则通过 `selected_rules` 参数传递给后端 API，`RuleRegistry` 据此过滤执行的规则列表。

### 5.5 向后兼容

- 未指定 `selected_rules` 时，默认运行当前凭证类型对应的所有 `default_enabled=true` 的规则
- `RuleResult` 数据结构不变
- API 接口保持兼容

## 六、未改动的部分

- 后端 API 接口不变
- 复核页面（review.py）不变
- 数据库模型不变（仅新增软删除字段 `deleted_at`）
