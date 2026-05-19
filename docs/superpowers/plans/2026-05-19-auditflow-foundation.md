# AuditFlow 基础设施 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 搭建 AuditFlow 后端骨架——数据模型、文件存储、REST API（任务/文件/运行生命周期），可通过 HTTP 创建任务、上传文件、启动异步运行。

**Architecture:** FastAPI + SQLAlchemy 2.0 async + aiosqlite + Pydantic v2。分层：routers（HTTP 层）→ services（业务逻辑）→ models（SQLAlchemy ORM）。文件本地存储 `storage/{task_id}/`。异步队列用 `asyncio.Queue` 实现，无外部依赖。

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy[asyncio], aiosqlite, Pydantic v2, python-multipart, uvicorn, pytest + httpx

---

## 文件结构总览

```
D:\AI\Codex\auditFlow\
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI 入口，挂载中间件和路由
│   ├── config.py            # Settings (pydantic-settings)
│   ├── database.py          # engine, async_session, Base
│   ├── errors.py            # 错误码枚举 + 统一异常类
│   ├── middleware.py         # Auth / RequestId / ErrorHandler
│   ├── models/
│   │   ├── __init__.py      # 导出所有模型，确保 Base.metadata 注册
│   │   ├── task.py
│   │   ├── file.py
│   │   ├── extraction.py
│   │   ├── document_instance.py
│   │   ├── match.py
│   │   ├── evidence.py
│   │   ├── review.py
│   │   ├── registry.py
│   │   └── analysis.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── common.py        # ApiResponse, ApiError, 分页
│   │   ├── task.py
│   │   ├── file.py
│   │   └── run.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── tasks.py         # POST /tasks, GET /tasks/{id}
│   │   ├── files.py         # POST /tasks/{id}/files, GET download
│   │   └── runs.py          # POST /tasks/{id}/runs, GET status, POST cancel
│   └── services/
│       ├── __init__.py
│       ├── task.py
│       ├── file.py
│       ├── storage.py       # 本地文件读写、哈希计算
│       └── run.py           # 异步任务队列 + 运行生命周期
├── storage/                 # 运行时创建，.gitignore
├── tests/
│   ├── __init__.py
│   ├── conftest.py          # async client fixture, test db
│   ├── test_tasks.py
│   ├── test_files.py
│   └── test_runs.py
├── requirements.txt
└── pyproject.toml
```

---

### Task 1: 项目骨架和依赖

**Files:**
- Create: `D:\AI\Codex\auditFlow\pyproject.toml`
- Create: `D:\AI\Codex\auditFlow\requirements.txt`
- Create: `D:\AI\Codex\auditFlow\app\__init__.py`
- Create: `D:\AI\Codex\auditFlow\tests\__init__.py`
- Create: `D:\AI\Codex\auditFlow\storage\.gitkeep`
- Create: `D:\AI\Codex\auditFlow\.gitignore`

- [ ] **Step 1: 创建 pyproject.toml**

```toml
[project]
name = "auditflow"
version = "0.1.0"
description = "AI审计抽凭工具"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.34.0",
    "sqlalchemy[asyncio]>=2.0.36",
    "aiosqlite>=0.20.0",
    "pydantic>=2.10.0",
    "pydantic-settings>=2.7.0",
    "python-multipart>=0.0.18",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3.0",
    "pytest-asyncio>=0.24.0",
    "httpx>=0.28.0",
]
```

- [ ] **Step 2: 创建 requirements.txt**

```text
fastapi>=0.115.0
uvicorn[standard]>=0.34.0
sqlalchemy[asyncio]>=2.0.36
aiosqlite>=0.20.0
pydantic>=2.10.0
pydantic-settings>=2.7.0
python-multipart>=0.0.18
```

- [ ] **Step 3: 创建目录结构和空文件**

```bash
mkdir -p D:/AI/Codex/auditFlow/app/models
mkdir -p D:/AI/Codex/auditFlow/app/schemas
mkdir -p D:/AI/Codex/auditFlow/app/routers
mkdir -p D:/AI/Codex/auditFlow/app/services
mkdir -p D:/AI/Codex/auditFlow/tests
mkdir -p D:/AI/Codex/auditFlow/storage
touch D:/AI/Codex/auditFlow/app/__init__.py
touch D:/AI/Codex/auditFlow/tests/__init__.py
touch D:/AI/Codex/auditFlow/storage/.gitkeep
```

- [ ] **Step 4: 创建 .gitignore**

```text
storage/*
!storage/.gitkeep
__pycache__/
*.pyc
.env
*.db
```

- [ ] **Step 5: 安装依赖并验证**

```bash
cd D:/AI/Codex/auditFlow && pip install -e ".[dev]"
```

Expected: 所有包安装成功，`pip list` 可见 fastapi, sqlalchemy, aiosqlite。

- [ ] **Step 6: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add -A && git commit -m "feat: project scaffolding with dependencies"
```

---

### Task 2: 配置模块

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\config.py`

- [ ] **Step 1: 编写 config.py**

```python
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    # Database
    database_url: str = "sqlite+aiosqlite:///auditflow.db"

    # Auth
    api_key: str = "dev-api-key-change-in-production"

    # File storage
    storage_root: str = "storage"
    max_attachment_size_mb: int = 10

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def max_attachment_size_bytes(self) -> int:
        return self.max_attachment_size_mb * 1024 * 1024


settings = Settings()
```

- [ ] **Step 2: 验证可导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.config import settings; print(settings.database_url)"
```

Expected: `sqlite+aiosqlite:///auditflow.db`

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/config.py && git commit -m "feat: add settings module"
```

---

### Task 3: 数据库引擎和会话

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\database.py`

- [ ] **Step 1: 编写 database.py**

```python
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(settings.database_url, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
```

- [ ] **Step 2: 验证引擎可启动**

```bash
cd D:/AI/Codex/auditFlow && python -c "
import asyncio
from app.database import engine, init_db, Base
asyncio.run(init_db())
print('DB initialized OK')
"
```

Expected: `DB initialized OK`，且当前目录出现 `auditflow.db` 文件。

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/database.py && git commit -m "feat: add database engine and session factory"
```

---

### Task 4: 错误码和统一异常

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\errors.py`

- [ ] **Step 1: 编写 errors.py**

```python
from enum import StrEnum


class ErrorCode(StrEnum):
    # 通用
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    CONFLICT = "CONFLICT"
    RATE_LIMITED = "RATE_LIMITED"
    INTERNAL_ERROR = "INTERNAL_ERROR"

    # 文件
    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"
    ATTACHMENT_FILE_TOO_LARGE = "ATTACHMENT_FILE_TOO_LARGE"
    VOUCHER_FILE_MISSING = "VOUCHER_FILE_MISSING"
    ATTACHMENT_FILE_MISSING = "ATTACHMENT_FILE_MISSING"
    FILE_HASH_DUPLICATED = "FILE_HASH_DUPLICATED"
    FILE_PREPROCESS_FAILED = "FILE_PREPROCESS_FAILED"

    # 任务
    TASK_NOT_FOUND = "TASK_NOT_FOUND"
    TASK_STATUS_INVALID = "TASK_STATUS_INVALID"
    RUN_NOT_FOUND = "RUN_NOT_FOUND"
    RUN_ALREADY_STARTED = "RUN_ALREADY_STARTED"
    RUN_FAILED = "RUN_FAILED"

    # 识别和校验
    EXTRACTION_SCHEMA_INVALID = "EXTRACTION_SCHEMA_INVALID"
    AI_OUTPUT_INVALID = "AI_OUTPUT_INVALID"
    MATCHING_FAILED = "MATCHING_FAILED"
    WORKPAPER_GENERATION_FAILED = "WORKPAPER_GENERATION_FAILED"


class AppError(Exception):
    def __init__(self, code: ErrorCode, message: str, status_code: int = 400, details: dict | None = None):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}
```

- [ ] **Step 2: 验证可导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "
from app.errors import ErrorCode, AppError
e = AppError(ErrorCode.TASK_NOT_FOUND, '任务不存在', 404, {'task_id': 'x'})
print(e.code, e.status_code)
"
```

Expected: `TASK_NOT_FOUND 404`

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/errors.py && git commit -m "feat: add error codes and AppError exception"
```

---

### Task 5: 统一响应 Schema

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\schemas\__init__.py`
- Create: `D:\AI\Codex\auditFlow\app\schemas\common.py`

- [ ] **Step 1: 编写 schemas/__init__.py**

```python
from app.schemas.common import ApiResponse, ApiError, PaginatedResponse
```

- [ ] **Step 2: 编写 schemas/common.py**

```python
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Generic, TypeVar
import uuid

from pydantic import BaseModel, Field


T = TypeVar("T")


class ApiError(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ApiResponse(BaseModel, Generic[T]):
    success: bool
    data: T | None = None
    error: ApiError | None = None
    request_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @classmethod
    def ok(cls, data: T, request_id: str = "") -> "ApiResponse[T]":
        return cls(success=True, data=data, error=None, request_id=request_id or uuid.uuid4().hex[:12])

    @classmethod
    def fail(cls, code: str, message: str, details: dict | None = None, request_id: str = "") -> "ApiResponse":
        return cls(
            success=False,
            data=None,
            error=ApiError(code=code, message=message, details=details),
            request_id=request_id or uuid.uuid4().hex[:12],
        )


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int
```

- [ ] **Step 3: 验证**

```bash
cd D:/AI/Codex/auditFlow && python -c "
from app.schemas.common import ApiResponse
r = ApiResponse.ok({'task_id': 't1'})
print(r.model_dump_json(indent=2))
f = ApiResponse.fail('TASK_NOT_FOUND', '任务不存在', {'task_id': 'x'})
print(f.model_dump_json(indent=2))
"
```

Expected: 输出两个完整的 JSON 响应结构。

- [ ] **Step 4: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/schemas/__init__.py app/schemas/common.py && git commit -m "feat: add unified API response schemas"
```

---

### Task 6: SQLAlchemy 模型——Task、File

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\models\__init__.py`
- Create: `D:\AI\Codex\auditFlow\app\models\task.py`
- Create: `D:\AI\Codex\auditFlow\app\models\file.py`

- [ ] **Step 1: 编写 models/task.py**

```python
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _new_id() -> str:
    return uuid.uuid4().hex[:16]


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Task(Base):
    __tablename__ = "task"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_name: Mapped[str | None] = mapped_column(String(200))
    entity_name: Mapped[str | None] = mapped_column(String(200))
    period: Mapped[str | None] = mapped_column(String(50))
    sample_no: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="created")
    callback_url: Mapped[str | None] = mapped_column(String(500))
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), default=_utcnow, onupdate=_utcnow)
```

- [ ] **Step 2: 编写 models/file.py**

```python
from __future__ import annotations

from sqlalchemy import String, Integer, Float, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class File(Base):
    __tablename__ = "file"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    role: Mapped[str] = mapped_column(String(20))
    file_name: Mapped[str] = mapped_column(String(500))
    file_path: Mapped[str] = mapped_column(String(1000))
    file_hash: Mapped[str] = mapped_column(String(128))
    mime_type: Mapped[str | None] = mapped_column(String(100))
    page_count: Mapped[int | None] = mapped_column(Integer)
    source_type: Mapped[str | None] = mapped_column(String(50))
    uploader: Mapped[str | None] = mapped_column(String(100))
    metadata_json: Mapped[str | None] = mapped_column(Text)
    evidence_reliability_score: Mapped[float | None] = mapped_column(Float)
    evidence_reliability_basis_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 3: 编写 models/__init__.py**

```python
from app.models.task import Task
from app.models.file import File

# 后续 task 会陆续添加其他模型
__all__ = ["Task", "File"]
```

- [ ] **Step 4: 创建表并验证**

```bash
cd D:/AI/Codex/auditFlow && python -c "
import asyncio
from app.database import engine, Base
from app.models import Task, File

async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print('Tables created:', list(Base.metadata.tables.keys()))

asyncio.run(main())
"
```

Expected: `Tables created: ['task', 'file']`

- [ ] **Step 5: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/models/__init__.py app/models/task.py app/models/file.py && git commit -m "feat: add Task and File ORM models"
```

---

### Task 7: SQLAlchemy 模型——DocumentInstance、Extraction

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\models\document_instance.py`
- Create: `D:\AI\Codex\auditFlow\app\models\extraction.py`
- Modify: `D:\AI\Codex\auditFlow\app\models\__init__.py`

- [ ] **Step 1: 编写 models/document_instance.py**

```python
from sqlalchemy import String, Integer, Float, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class DocumentInstance(Base):
    __tablename__ = "document_instance"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    file_id: Mapped[str] = mapped_column(String(32))
    document_type: Mapped[str] = mapped_column(String(100))
    instance_index: Mapped[int] = mapped_column(Integer)
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    region_json: Mapped[str | None] = mapped_column(Text)
    split_basis: Mapped[str | None] = mapped_column(Text)
    split_confidence: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 2: 编写 models/extraction.py**

```python
from sqlalchemy import String, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class Extraction(Base):
    __tablename__ = "extraction"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    file_id: Mapped[str] = mapped_column(String(32))
    instance_id: Mapped[str | None] = mapped_column(String(32))
    document_type: Mapped[str] = mapped_column(String(100))
    schema_name: Mapped[str | None] = mapped_column(String(100))
    schema_version: Mapped[str | None] = mapped_column(String(50))
    schema_hash: Mapped[str | None] = mapped_column(String(128))
    model_version: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    extracted_json: Mapped[str | None] = mapped_column(Text)
    confidence_json: Mapped[str | None] = mapped_column(Text)
    validation_status: Mapped[str | None] = mapped_column(String(30))
    validation_errors_json: Mapped[str | None] = mapped_column(Text)
    needs_review: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 3: 更新 models/__init__.py**

```python
from app.models.task import Task
from app.models.file import File
from app.models.document_instance import DocumentInstance
from app.models.extraction import Extraction

__all__ = ["Task", "File", "DocumentInstance", "Extraction"]
```

- [ ] **Step 4: 验证建表**

```bash
cd D:/AI/Codex/auditFlow && python -c "
import asyncio
from app.database import engine, Base
from app.models import Task, File, DocumentInstance, Extraction

async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print('Tables:', sorted(Base.metadata.tables.keys()))

asyncio.run(main())
"
```

Expected: `Tables: ['document_instance', 'extraction', 'file', 'task']`

- [ ] **Step 5: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/models/ && git commit -m "feat: add DocumentInstance and Extraction models"
```

---

### Task 8: SQLAlchemy 模型——Match、FieldEvidence

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\models\match.py`
- Create: `D:\AI\Codex\auditFlow\app\models\evidence.py`
- Modify: `D:\AI\Codex\auditFlow\app\models\__init__.py`

- [ ] **Step 1: 编写 models/match.py**

```python
from sqlalchemy import String, Integer, Float, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class VoucherDocumentMatch(Base):
    __tablename__ = "voucher_document_match"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    voucher_extraction_id: Mapped[str] = mapped_column(String(32))
    voucher_entry_index: Mapped[int] = mapped_column(Integer)
    document_instance_id: Mapped[str] = mapped_column(String(32))
    match_type: Mapped[str] = mapped_column(String(30))
    allocation_amount: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(10))
    match_score: Mapped[float | None] = mapped_column(Float)
    match_basis_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="auto")
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 2: 编写 models/evidence.py**

```python
from sqlalchemy import String, Integer, Float, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class FieldEvidence(Base):
    __tablename__ = "field_evidence"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    extraction_id: Mapped[str] = mapped_column(String(32))
    file_id: Mapped[str] = mapped_column(String(32))
    instance_id: Mapped[str | None] = mapped_column(String(32))
    field_path: Mapped[str] = mapped_column(String(200))
    field_value: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    page_no: Mapped[int | None] = mapped_column(Integer)
    region_json: Mapped[str | None] = mapped_column(Text)
    source_text: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    schema_version: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 3: 更新 models/__init__.py**

```python
from app.models.task import Task
from app.models.file import File
from app.models.document_instance import DocumentInstance
from app.models.extraction import Extraction
from app.models.match import VoucherDocumentMatch
from app.models.evidence import FieldEvidence

__all__ = [
    "Task", "File", "DocumentInstance", "Extraction",
    "VoucherDocumentMatch", "FieldEvidence",
]
```

- [ ] **Step 4: 验证建表**

```bash
cd D:/AI/Codex/auditFlow && python -c "
import asyncio
from app.database import engine, Base
from app.models import *

async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print('Tables:', sorted(Base.metadata.tables.keys()))

asyncio.run(main())
"
```

Expected: `Tables: ['document_instance', 'extraction', 'field_evidence', 'file', 'task', 'voucher_document_match']`

- [ ] **Step 5: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/models/ && git commit -m "feat: add VoucherDocumentMatch and FieldEvidence models"
```

---

### Task 9: SQLAlchemy 模型——Review、Registry、Analysis

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\models\review.py`
- Create: `D:\AI\Codex\auditFlow\app\models\registry.py`
- Create: `D:\AI\Codex\auditFlow\app\models\analysis.py`
- Modify: `D:\AI\Codex\auditFlow\app\models\__init__.py`

- [ ] **Step 1: 编写 models/review.py**

```python
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class ReviewRecord(Base):
    __tablename__ = "review_record"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    target_type: Mapped[str] = mapped_column(String(30))
    target_id: Mapped[str] = mapped_column(String(32))
    field_path: Mapped[str | None] = mapped_column(String(200))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(String(30))
    reviewer: Mapped[str | None] = mapped_column(String(100))
    review_comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 2: 编写 models/registry.py**

```python
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class SchemaRegistry(Base):
    __tablename__ = "schema_registry"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    schema_name: Mapped[str] = mapped_column(String(100))
    schema_version: Mapped[str] = mapped_column(String(50))
    schema_hash: Mapped[str] = mapped_column(String(128))
    schema_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)


class PromptRegistry(Base):
    __tablename__ = "prompt_registry"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    prompt_name: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(50))
    prompt_text: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 3: 编写 models/analysis.py**

```python
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class Analysis(Base):
    __tablename__ = "analysis"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    rule_results_json: Mapped[str | None] = mapped_column(Text)
    ai_risk_json: Mapped[str | None] = mapped_column(Text)
    workpaper_path: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 4: 更新 models/__init__.py**

```python
from app.models.task import Task
from app.models.file import File
from app.models.document_instance import DocumentInstance
from app.models.extraction import Extraction
from app.models.match import VoucherDocumentMatch
from app.models.evidence import FieldEvidence
from app.models.review import ReviewRecord
from app.models.registry import SchemaRegistry, PromptRegistry
from app.models.analysis import Analysis

__all__ = [
    "Task", "File", "DocumentInstance", "Extraction",
    "VoucherDocumentMatch", "FieldEvidence", "ReviewRecord",
    "SchemaRegistry", "PromptRegistry", "Analysis",
]
```

- [ ] **Step 5: 验证全部 10 张表**

```bash
cd D:/AI/Codex/auditFlow && python -c "
import asyncio
from app.database import engine, Base
from app.models import *

async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    tables = sorted(Base.metadata.tables.keys())
    print(f'{len(tables)} tables:', tables)
    assert len(tables) == 10

asyncio.run(main())
"
```

Expected: `10 tables: ['analysis', 'document_instance', 'extraction', 'field_evidence', 'file', 'prompt_registry', 'review_record', 'schema_registry', 'task', 'voucher_document_match']`

- [ ] **Step 6: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/models/ && git commit -m "feat: add ReviewRecord, SchemaRegistry, PromptRegistry, Analysis models — all 10 tables complete"
```

---

### Task 10: 中间件——Auth、RequestId、ErrorHandler

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\middleware.py`

- [ ] **Step 1: 编写 middleware.py**

```python
from __future__ import annotations

import uuid
import time
import logging

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import settings
from app.errors import AppError

logger = logging.getLogger("auditflow")


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # 健康检查不需鉴权
        if request.url.path in ("/health", "/favicon.ico"):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": "UNAUTHORIZED", "message": "缺少认证令牌", "details": None},
                    "request_id": getattr(request.state, "request_id", ""),
                    "timestamp": "",
                },
            )

        token = auth_header[7:]
        if token != settings.api_key:
            return JSONResponse(
                status_code=401,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": "UNAUTHORIZED", "message": "无效的 API Key", "details": None},
                    "request_id": getattr(request.state, "request_id", ""),
                    "timestamp": "",
                },
            )

        return await call_next(request)


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        from datetime import datetime, timezone

        try:
            response = await call_next(request)
            return response
        except AppError as e:
            return JSONResponse(
                status_code=e.status_code,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": e.code, "message": e.message, "details": e.details},
                    "request_id": getattr(request.state, "request_id", ""),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        except Exception:
            logger.exception("Unhandled exception")
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": "INTERNAL_ERROR", "message": "服务内部错误", "details": None},
                    "request_id": getattr(request.state, "request_id", ""),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
```

- [ ] **Step 2: 验证可导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.middleware import AuthMiddleware, RequestIdMiddleware, ErrorHandlerMiddleware; print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/middleware.py && git commit -m "feat: add Auth, RequestId, ErrorHandler middleware"
```

---

### Task 11: 文件存储服务

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\__init__.py`
- Create: `D:\AI\Codex\auditFlow\app\services\storage.py`

- [ ] **Step 1: 编写 services/storage.py**

```python
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from app.config import settings


def _task_dir(task_id: str) -> Path:
    return Path(settings.storage_root) / task_id


def ensure_dirs(task_id: str) -> tuple[Path, Path]:
    original = _task_dir(task_id) / "original"
    derived = _task_dir(task_id) / "derived"
    original.mkdir(parents=True, exist_ok=True)
    derived.mkdir(parents=True, exist_ok=True)
    return original, derived


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return f"sha256:{h.hexdigest()}"


def save_upload(task_id: str, content: bytes, file_name: str) -> tuple[str, str]:
    """
    保存上传文件到 storage/{task_id}/original/
    返回 (相对路径, sha256)
    """
    original_dir, _ = ensure_dirs(task_id)
    dest = original_dir / file_name
    # 处理重名
    stem, ext = os.path.splitext(file_name)
    counter = 1
    while dest.exists():
        dest = original_dir / f"{stem}_{counter}{ext}"
        counter += 1
    dest.write_bytes(content)
    file_hash = compute_sha256(dest)
    rel_path = str(dest.relative_to(Path(settings.storage_root)))
    return rel_path, file_hash


def get_abs_path(relative_path: str) -> Path:
    return Path(settings.storage_root) / relative_path


def delete_task_files(task_id: str) -> None:
    task_dir = _task_dir(task_id)
    if task_dir.exists():
        shutil.rmtree(task_dir)
```

- [ ] **Step 2: 写测试验证存储逻辑**

```bash
cd D:/AI/Codex/auditFlow && python -c "
from app.services.storage import save_upload, get_abs_path, ensure_dirs
import os

path, h = save_upload('test_task', b'hello world', 'test.txt')
print('Path:', path)
print('Hash:', h)
abs_path = get_abs_path(path)
print('Exists:', abs_path.exists())
print('Content:', abs_path.read_bytes())
# 清理
from app.services.storage import delete_task_files
delete_task_files('test_task')
print('Cleanup OK')
"
```

Expected: 文件创建成功，哈希正确，清理后目录删除。

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/services/__init__.py app/services/storage.py && git commit -m "feat: add file storage service with SHA-256 hashing"
```

---

### Task 12: 请求 Schema——Task、File、Run

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\schemas\task.py`
- Create: `D:\AI\Codex\auditFlow\app\schemas\file.py`
- Create: `D:\AI\Codex\auditFlow\app\schemas\run.py`
- Modify: `D:\AI\Codex\auditFlow\app\schemas\__init__.py`

- [ ] **Step 1: 编写 schemas/task.py**

```python
from __future__ import annotations

from pydantic import BaseModel, Field


class TaskCreateRequest(BaseModel):
    project_name: str | None = None
    entity_name: str | None = None
    period: str | None = None
    sample_no: str | None = None
    callback_url: str | None = None
    metadata: dict | None = None


class TaskResponse(BaseModel):
    id: str
    project_name: str | None
    entity_name: str | None
    period: str | None
    sample_no: str | None
    status: str
    callback_url: str | None
    metadata_json: str | None
    created_at: str
    updated_at: str


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    page: int
    page_size: int
    total: int
```

- [ ] **Step 2: 编写 schemas/file.py**

```python
from __future__ import annotations

from pydantic import BaseModel


class FileInfo(BaseModel):
    file_id: str
    file_name: str
    file_hash: str
    file_size: int
    mime_type: str | None = None


class FileUploadResponse(BaseModel):
    task_id: str
    status: str
    voucher_file: FileInfo | None = None
    attachment_files: list[FileInfo] = []


class FileDownloadInfo(BaseModel):
    file_id: str
    file_name: str
    file_path: str
    mime_type: str | None
    download_url: str
```

- [ ] **Step 3: 编写 schemas/run.py**

```python
from __future__ import annotations

from pydantic import BaseModel, Field


class RunCreateRequest(BaseModel):
    run_mode: str = "full"
    options: dict | None = None


class RunStatusResponse(BaseModel):
    task_id: str
    run_id: str
    status: str
    progress: int = 0
    current_step: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
```

- [ ] **Step 4: 更新 schemas/__init__.py**

```python
from app.schemas.common import ApiResponse, ApiError, PaginatedResponse
from app.schemas.task import TaskCreateRequest, TaskResponse, TaskListResponse
from app.schemas.file import FileInfo, FileUploadResponse, FileDownloadInfo
from app.schemas.run import RunCreateRequest, RunStatusResponse
```

- [ ] **Step 5: 验证所有 Schema**

```bash
cd D:/AI/Codex/auditFlow && python -c "
from app.schemas.task import TaskCreateRequest, TaskResponse
from app.schemas.file import FileInfo, FileUploadResponse
from app.schemas.run import RunCreateRequest, RunStatusResponse

t = TaskCreateRequest(project_name='test', sample_no='AP-001')
print('TaskCreate:', t.model_dump())

r = RunCreateRequest(run_mode='full')
print('RunCreate:', r.model_dump())

f = FileInfo(file_id='f1', file_name='a.pdf', file_hash='sha256:abc', file_size=1024)
print('FileInfo:', f.model_dump())
print('All schemas OK')
"
```

Expected: 所有 Schema 正常序列化。

- [ ] **Step 6: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/schemas/ && git commit -m "feat: add Task, File, Run request/response schemas"
```

---

### Task 13: Task Service + Router

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\task.py`
- Create: `D:\AI\Codex\auditFlow\app\routers\__init__.py`
- Create: `D:\AI\Codex\auditFlow\app\routers\tasks.py`

- [ ] **Step 1: 编写 services/task.py**

```python
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
from app.models.task import Task


async def create_task(
    db: AsyncSession,
    project_name: str | None,
    entity_name: str | None,
    period: str | None,
    sample_no: str | None,
    callback_url: str | None,
    metadata: dict | None,
) -> Task:
    task = Task(
        project_name=project_name,
        entity_name=entity_name,
        period=period,
        sample_no=sample_no,
        callback_url=callback_url,
        metadata_json=json.dumps(metadata, ensure_ascii=False) if metadata else None,
    )
    db.add(task)
    await db.flush()
    return task


async def get_task(db: AsyncSession, task_id: str) -> Task:
    stmt = select(Task).where(Task.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    if task is None:
        raise AppError(ErrorCode.TASK_NOT_FOUND, f"任务 {task_id} 不存在", 404, {"task_id": task_id})
    return task


async def list_tasks(
    db: AsyncSession, page: int = 1, page_size: int = 20
) -> tuple[list[Task], int]:
    count_stmt = select(Task).order_by(Task.created_at.desc())
    count_result = await db.execute(count_stmt)
    total = len(count_result.all())  # SQLite 不支持窗口函数，简化处理

    stmt = select(Task).order_by(Task.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    items = list(result.scalars().all())

    # 重新取 total（上面拿的是 scalar 列表，不是 count）
    from sqlalchemy import func
    count_q = select(func.count(Task.id))
    total = (await db.execute(count_q)).scalar() or 0

    return items, total


async def update_task_status(db: AsyncSession, task_id: str, status: str) -> Task:
    task = await get_task(db, task_id)
    task.status = status
    await db.flush()
    return task
```

- [ ] **Step 2: 编写 routers/tasks.py**

```python
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.task import TaskCreateRequest, TaskResponse, TaskListResponse
from app.services import task as task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", status_code=201)
async def create_task(req: TaskCreateRequest, db: AsyncSession = Depends(get_db)):
    task = await task_service.create_task(
        db, req.project_name, req.entity_name, req.period,
        req.sample_no, req.callback_url, req.metadata,
    )
    return ApiResponse.ok(
        {"task_id": task.id, "status": task.status}
    )


@router.get("/{task_id}")
async def get_task(task_id: str, db: AsyncSession = Depends(get_db)):
    task = await task_service.get_task(db, task_id)
    return ApiResponse.ok(TaskResponse(
        id=task.id,
        project_name=task.project_name,
        entity_name=task.entity_name,
        period=task.period,
        sample_no=task.sample_no,
        status=task.status,
        callback_url=task.callback_url,
        metadata_json=task.metadata_json,
        created_at=task.created_at,
        updated_at=task.updated_at,
    ))


@router.get("")
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    items, total = await task_service.list_tasks(db, page, page_size)
    return ApiResponse.ok(TaskListResponse(
        items=[
            TaskResponse(
                id=t.id, project_name=t.project_name, entity_name=t.entity_name,
                period=t.period, sample_no=t.sample_no, status=t.status,
                callback_url=t.callback_url, metadata_json=t.metadata_json,
                created_at=t.created_at, updated_at=t.updated_at,
            )
            for t in items
        ],
        page=page, page_size=page_size, total=total,
    ))
```

- [ ] **Step 3: 编写 routers/__init__.py**

```python
# Router package
```

- [ ] **Step 4: 快速验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.routers.tasks import router; print('Router OK, routes:', [r.path for r in router.routes])"
```

Expected: `Router OK, routes: ['', '/{task_id}', '']`

- [ ] **Step 5: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/services/task.py app/routers/ && git commit -m "feat: add Task service and router"
```

---

### Task 14: File Service + Router

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\file.py`
- Create: `D:\AI\Codex\auditFlow\app\routers\files.py`

- [ ] **Step 1: 编写 services/file.py**

```python
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import AppError, ErrorCode
from app.models.file import File
from app.services.storage import save_upload, get_abs_path


async def save_voucher_file(
    db: AsyncSession, task_id: str, file_name: str, content: bytes,
    mime_type: str | None, uploader: str | None,
) -> File:
    rel_path, file_hash = save_upload(task_id, content, file_name)

    f = File(
        task_id=task_id,
        role="voucher",
        file_name=file_name,
        file_path=rel_path,
        file_hash=file_hash,
        mime_type=mime_type,
        source_type="local_upload",
        uploader=uploader,
    )
    db.add(f)
    await db.flush()
    return f


async def save_attachment_file(
    db: AsyncSession, task_id: str, file_name: str, content: bytes,
    mime_type: str | None, uploader: str | None,
) -> File:
    if len(content) > settings.max_attachment_size_bytes:
        raise AppError(
            ErrorCode.ATTACHMENT_FILE_TOO_LARGE,
            f"单个附件文件不能超过 {settings.max_attachment_size_mb}MB",
            400,
            {"file_name": file_name, "max_size_mb": settings.max_attachment_size_mb},
        )

    rel_path, file_hash = save_upload(task_id, content, file_name)

    f = File(
        task_id=task_id,
        role="attachment",
        file_name=file_name,
        file_path=rel_path,
        file_hash=file_hash,
        mime_type=mime_type,
        source_type="local_upload",
        uploader=uploader,
    )
    db.add(f)
    await db.flush()
    return f


async def get_task_files(db: AsyncSession, task_id: str) -> list[File]:
    stmt = select(File).where(File.task_id == task_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_file(db: AsyncSession, file_id: str) -> File:
    stmt = select(File).where(File.id == file_id)
    result = await db.execute(stmt)
    f = result.scalar_one_or_none()
    if f is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, f"文件 {file_id} 不存在", 404, {"file_id": file_id})
    return f


async def check_duplicate_hash(db: AsyncSession, task_id: str, file_hash: str) -> File | None:
    stmt = select(File).where(File.task_id == task_id, File.file_hash == file_hash)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()
```

- [ ] **Step 2: 编写 routers/files.py**

```python
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.errors import AppError, ErrorCode
from app.schemas.common import ApiResponse
from app.schemas.file import FileInfo, FileUploadResponse
from app.services import file as file_service
from app.services import storage

router = APIRouter()


@router.post("/tasks/{task_id}/files")
async def upload_files(
    task_id: str,
    voucher: UploadFile | None = File(None),
    attachments: list[UploadFile] = File(default=[]),
    file_metadata: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
    uploader = None
    if file_metadata:
        meta = json.loads(file_metadata)
        uploader = meta.get("uploader")

    voucher_info = None
    if voucher is not None:
        content = await voucher.read()
        f = await file_service.save_voucher_file(
            db, task_id, voucher.filename or "voucher", content,
            voucher.content_type, uploader,
        )
        voucher_info = FileInfo(
            file_id=f.id, file_name=f.file_name, file_hash=f.file_hash,
            file_size=len(content), mime_type=f.mime_type,
        )
    else:
        raise AppError(ErrorCode.VOUCHER_FILE_MISSING, "缺少记账凭证文件", 400)

    attachment_infos: list[FileInfo] = []
    for att in attachments:
        content = await att.read()
        f = await file_service.save_attachment_file(
            db, task_id, att.filename or "attachment", content,
            att.content_type, uploader,
        )
        attachment_infos.append(FileInfo(
            file_id=f.id, file_name=f.file_name, file_hash=f.file_hash,
            file_size=len(content), mime_type=f.mime_type,
        ))

    if not attachment_infos:
        raise AppError(ErrorCode.ATTACHMENT_FILE_MISSING, "缺少附件文件", 400)

    await file_service.update_task_status(db, task_id, "files_uploaded")

    return ApiResponse.ok(FileUploadResponse(
        task_id=task_id,
        status="files_uploaded",
        voucher_file=voucher_info,
        attachment_files=attachment_infos,
    ))


@router.get("/tasks/{task_id}/files/{file_id}/download")
async def download_file(
    task_id: str,
    file_id: str,
    variant: str = "original",
    db: AsyncSession = Depends(get_db),
):
    f = await file_service.get_file(db, file_id)
    abs_path = storage.get_abs_path(f.file_path)
    if not abs_path.exists():
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "文件物理路径不存在", 404, {"file_id": file_id})
    return FileResponse(
        path=str(abs_path),
        filename=f.file_name,
        media_type=f.mime_type or "application/octet-stream",
    )
```

Update `services/file.py` to include the missing import:

```python
from app.services.task import update_task_status
```

- [ ] **Step 3: 验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.routers.files import router; print('File router OK')"
```

Expected: `File router OK`

- [ ] **Step 4: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/services/file.py app/routers/files.py && git commit -m "feat: add File service and upload/download router"
```

---

### Task 15: Run Service（异步队列）+ Router

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\run.py`
- Create: `D:\AI\Codex\auditFlow\app\routers\runs.py`

- [ ] **Step 1: 编写 services/run.py**

```python
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
from app.models.task import Task


@dataclass
class RunState:
    run_id: str
    task_id: str
    status: str  # queued, preprocessing, extracting, matching, validating, analyzing, generating_workpaper, completed, failed, cancelled
    progress: int = 0
    current_step: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    _cancel_event: asyncio.Event = field(default_factory=asyncio.Event)


# In-memory run store (MVP: 重启后丢失运行状态，但数据库结果保留)
_runs: dict[str, RunState] = {}
_run_queue: asyncio.Queue[RunState] = asyncio.Queue()


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


async def create_run(task_id: str, run_mode: str, options: dict | None) -> RunState:
    run_id = uuid.uuid4().hex[:16]
    state = RunState(
        run_id=run_id,
        task_id=task_id,
        status="queued",
        current_step="等待处理",
    )
    _runs[run_id] = state
    await _run_queue.put(state)
    return state


async def get_run(run_id: str) -> RunState:
    state = _runs.get(run_id)
    if state is None:
        raise AppError(ErrorCode.RUN_NOT_FOUND, f"运行 {run_id} 不存在", 404, {"run_id": run_id})
    return state


async def cancel_run(run_id: str) -> RunState:
    state = await get_run(run_id)
    if state.status in ("completed", "failed", "cancelled"):
        raise AppError(
            ErrorCode.TASK_STATUS_INVALID,
            f"运行 {run_id} 当前状态 {state.status}，无法取消",
            409, {"run_id": run_id, "current_status": state.status},
        )
    state._cancel_event.set()
    state.status = "cancelled"
    state.finished_at = _utcnow()
    return state


async def update_run_status(run_id: str, status: str, progress: int = 0, current_step: str | None = None):
    state = await get_run(run_id)
    state.status = status
    state.progress = progress
    if current_step:
        state.current_step = current_step
    if status == "completed" or status == "failed":
        state.finished_at = _utcnow()
    if status == "preprocessing" and state.started_at is None:
        state.started_at = _utcnow()


async def is_cancelled(run_id: str) -> bool:
    state = _runs.get(run_id)
    return state._cancel_event.is_set() if state else False


# 后台 worker：消费队列中的运行请求
async def run_worker() -> None:
    """
    后台 worker，逐条消费队列。
    当前 MVP 阶段：只更新状态，实际 AI 识别逻辑在 Plan B/C 接入。
    """
    while True:
        run_state = await _run_queue.get()
        try:
            run_state.status = "preprocessing"
            run_state.started_at = _utcnow()
            run_state.current_step = "文件预处理"

            # 模拟步骤推进（实际逻辑在后续 plan 接入）
            steps = [
                ("preprocessing", 10, "文件预处理"),
                ("extracting", 30, "凭证和附件识别"),
                ("matching", 50, "凭证与单据匹配"),
                ("validating", 65, "规则校验"),
                ("analyzing", 80, "AI风险分析"),
                ("generating_workpaper", 95, "底稿生成"),
            ]

            for status, progress, step_name in steps:
                if run_state._cancel_event.is_set():
                    break
                await asyncio.sleep(0.5)  # 模拟耗时，后续版本替换为实际调用
                run_state.status = status
                run_state.progress = progress
                run_state.current_step = step_name

            if not run_state._cancel_event.is_set():
                run_state.status = "completed"
                run_state.progress = 100
                run_state.current_step = "完成"
                run_state.finished_at = _utcnow()

        except Exception as e:
            run_state.status = "failed"
            run_state.error = str(e)
            run_state.finished_at = _utcnow()
        finally:
            _run_queue.task_done()
```

- [ ] **Step 2: 编写 routers/runs.py**

```python
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.run import RunCreateRequest, RunStatusResponse
from app.services import run as run_service
from app.services import task as task_service

router = APIRouter()


@router.post("/tasks/{task_id}/runs", status_code=201)
async def create_run(
    task_id: str,
    req: RunCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    # 验证任务存在
    await task_service.get_task(db, task_id)
    # 更新任务状态
    await task_service.update_task_status(db, task_id, "running")

    state = await run_service.create_run(task_id, req.run_mode, req.options)
    return ApiResponse.ok({
        "task_id": task_id,
        "run_id": state.run_id,
        "status": state.status,
    })


@router.get("/tasks/{task_id}/runs/{run_id}")
async def get_run_status(
    task_id: str,
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    await task_service.get_task(db, task_id)
    state = await run_service.get_run(run_id)
    return ApiResponse.ok(RunStatusResponse(
        task_id=state.task_id,
        run_id=state.run_id,
        status=state.status,
        progress=state.progress,
        current_step=state.current_step,
        started_at=state.started_at,
        finished_at=state.finished_at,
        error=state.error,
    ))


@router.post("/tasks/{task_id}/runs/{run_id}/cancel")
async def cancel_run(
    task_id: str,
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    await task_service.get_task(db, task_id)
    state = await run_service.cancel_run(run_id)
    return ApiResponse.ok({
        "task_id": task_id,
        "run_id": state.run_id,
        "status": state.status,
    })
```

- [ ] **Step 3: 验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.routers.runs import router; from app.services.run import run_worker; print('Run router + worker OK')"
```

Expected: `Run router + worker OK`

- [ ] **Step 4: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/services/run.py app/routers/runs.py && git commit -m "feat: add Run service with async queue and router"
```

---

### Task 16: FastAPI 入口——main.py 组装

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\main.py`

- [ ] **Step 1: 编写 main.py**

```python
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db
from app.middleware import AuthMiddleware, ErrorHandlerMiddleware, RequestIdMiddleware
from app.routers.tasks import router as task_router
from app.routers.files import router as file_router
from app.routers.runs import router as run_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时：初始化数据库
    await init_db()
    # 启动后台 worker
    from app.services.run import run_worker
    worker_task = asyncio.create_task(run_worker())
    yield
    # 关闭时：取消 worker
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="AuditFlow",
    version="0.1.0",
    lifespan=lifespan,
)

# 中间件：ErrorHandler 最外层，Auth 和 RequestId 在内部
app.add_middleware(ErrorHandlerMiddleware)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(AuthMiddleware)

# 路由
app.include_router(task_router, prefix="/api/v1")
app.include_router(file_router, prefix="/api/v1")
app.include_router(run_router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 2: 启动服务验证**

```bash
cd D:/AI/Codex/auditFlow && timeout 5 python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 2>&1 || true
```

Expected: 服务启动，`Application startup complete.`

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/main.py && git commit -m "feat: assemble FastAPI app with middleware and routers"
```

---

### Task 17: 测试基础设施和 Task API 测试

**Files:**
- Create: `D:\AI\Codex\auditFlow\tests\conftest.py`
- Create: `D:\AI\Codex\auditFlow\tests\test_tasks.py`

- [ ] **Step 1: 编写 tests/conftest.py**

```python
from __future__ import annotations

import asyncio

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.database import Base, get_db
from app.main import app


TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(autouse=True)
def override_settings():
    settings.database_url = TEST_DB_URL
    settings.api_key = "test-api-key"


@pytest_asyncio.fixture
async def engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(engine):
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-api-key"}
```

- [ ] **Step 2: 编写 tests/test_tasks.py**

```python
import pytest


@pytest.mark.asyncio
async def test_create_task(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "2026年年审",
        "entity_name": "某某公司",
        "period": "2026-01",
        "sample_no": "AP-001",
    }, headers=auth_headers)

    assert resp.status_code == 201
    data = resp.json()
    assert data["success"] is True
    assert "task_id" in data["data"]
    assert data["data"]["status"] == "created"


@pytest.mark.asyncio
async def test_get_task(client, auth_headers):
    # 先创建
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test", "sample_no": "S-001",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    # 再查询
    resp = await client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["id"] == task_id
    assert data["project_name"] == "test"


@pytest.mark.asyncio
async def test_get_task_not_found(client, auth_headers):
    resp = await client.get("/api/v1/tasks/nonexistent", headers=auth_headers)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "TASK_NOT_FOUND"


@pytest.mark.asyncio
async def test_list_tasks(client, auth_headers):
    # 创建两个任务
    await client.post("/api/v1/tasks", json={"project_name": "p1"}, headers=auth_headers)
    await client.post("/api/v1/tasks", json={"project_name": "p2"}, headers=auth_headers)

    resp = await client.get("/api/v1/tasks?page=1&page_size=10", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 2
    assert len(data["items"]) == 2


@pytest.mark.asyncio
async def test_unauthorized(client):
    resp = await client.post("/api/v1/tasks", json={"project_name": "test"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"
```

- [ ] **Step 3: 运行测试**

```bash
cd D:/AI/Codex/auditFlow && python -m pytest tests/test_tasks.py -v
```

Expected: 5 tests pass.

- [ ] **Step 4: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add tests/conftest.py tests/test_tasks.py && git commit -m "test: add Task API integration tests"
```

---

### Task 18: 文件上传 API 测试

**Files:**
- Create: `D:\AI\Codex\auditFlow\tests\test_files.py`

- [ ] **Step 1: 编写 tests/test_files.py**

```python
import io

import pytest


@pytest.mark.asyncio
async def test_upload_files(client, auth_headers):
    # 先创建任务
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test", "sample_no": "S-001",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    # 上传凭证 + 附件
    voucher_content = b"voucher pdf content"
    attachment_content = b"invoice pdf content"

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(voucher_content), "application/pdf")),
            ("attachments", ("invoice.pdf", io.BytesIO(attachment_content), "application/pdf")),
        ],
        data={"file_metadata": '{"uploader":"auditor_a"}'},
        headers=auth_headers,
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["status"] == "files_uploaded"
    assert data["voucher_file"]["file_name"] == "voucher.pdf"
    assert len(data["attachment_files"]) == 1
    assert data["attachment_files"][0]["file_name"] == "invoice.pdf"


@pytest.mark.asyncio
async def test_upload_missing_voucher(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("attachments", ("invoice.pdf", io.BytesIO(b"content"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VOUCHER_FILE_MISSING"


@pytest.mark.asyncio
async def test_upload_missing_attachments(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"content"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "ATTACHMENT_FILE_MISSING"


@pytest.mark.asyncio
async def test_download_file(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    upload_resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"voucher content"), "application/pdf")),
            ("attachments", ("invoice.pdf", io.BytesIO(b"attachment content"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    file_id = upload_resp.json()["data"]["voucher_file"]["file_id"]

    download_resp = await client.get(
        f"/api/v1/tasks/{task_id}/files/{file_id}/download",
        headers=auth_headers,
    )
    assert download_resp.status_code == 200
    assert download_resp.content == b"voucher content"


@pytest.mark.asyncio
async def test_attachment_too_large(client, auth_headers, monkeypatch):
    from app import config
    monkeypatch.setattr(config.settings, "max_attachment_size_mb", 1)

    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    big_content = b"x" * (2 * 1024 * 1024)  # 2MB

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"ok"), "application/pdf")),
            ("attachments", ("big.pdf", io.BytesIO(big_content), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "ATTACHMENT_FILE_TOO_LARGE"
```

- [ ] **Step 2: 运行测试**

```bash
cd D:/AI/Codex/auditFlow && python -m pytest tests/test_files.py -v
```

Expected: 5 tests pass.

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add tests/test_files.py && git commit -m "test: add File upload/download integration tests"
```

---

### Task 19: Run API 测试

**Files:**
- Create: `D:\AI\Codex\auditFlow\tests\test_runs.py`

- [ ] **Step 1: 编写 tests/test_runs.py**

```python
import io

import pytest


async def _create_task_and_upload(client, auth_headers) -> str:
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test", "sample_no": "S-001",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"v"), "application/pdf")),
            ("attachments", ("invoice.pdf", io.BytesIO(b"a"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    return task_id


@pytest.mark.asyncio
async def test_create_run(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    resp = await client.post(f"/api/v1/tasks/{task_id}/runs", json={
        "run_mode": "full",
    }, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["task_id"] == task_id
    assert "run_id" in data
    assert data["status"] == "queued"


@pytest.mark.asyncio
async def test_get_run_status(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    create_resp = await client.post(
        f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"},
        headers=auth_headers,
    )
    run_id = create_resp.json()["data"]["run_id"]

    resp = await client.get(
        f"/api/v1/tasks/{task_id}/runs/{run_id}", headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["run_id"] == run_id
    assert data["status"] in ("queued", "preprocessing", "extracting")


@pytest.mark.asyncio
async def test_cancel_run(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    create_resp = await client.post(
        f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"},
        headers=auth_headers,
    )
    run_id = create_resp.json()["data"]["run_id"]

    cancel_resp = await client.post(
        f"/api/v1/tasks/{task_id}/runs/{run_id}/cancel", headers=auth_headers,
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["data"]["status"] == "cancelled"


@pytest.mark.asyncio
async def test_run_not_found(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    resp = await client.get(
        f"/api/v1/tasks/{task_id}/runs/nonexistent", headers=auth_headers,
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "RUN_NOT_FOUND"


@pytest.mark.asyncio
async def test_create_run_task_not_found(client, auth_headers):
    resp = await client.post("/api/v1/tasks/nonexistent/runs", json={
        "run_mode": "full",
    }, headers=auth_headers)
    assert resp.status_code == 404
```

- [ ] **Step 2: 运行测试**

```bash
cd D:/AI/Codex/auditFlow && python -m pytest tests/test_runs.py -v
```

Expected: 5 tests pass.

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add tests/test_runs.py && git commit -m "test: add Run API integration tests"
```

---

### Task 20: 全流程集成测试 + 最终验证

- [ ] **Step 1: 运行全部测试套件**

```bash
cd D:/AI/Codex/auditFlow && python -m pytest tests/ -v
```

Expected: 15 tests pass (5 task + 5 file + 5 run).

- [ ] **Step 2: 启动实际服务做端到端冒烟测试**

Terminal 1:
```bash
cd D:/AI/Codex/auditFlow && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Terminal 2:
```bash
# 1) 创建任务
curl -s -X POST "http://localhost:8000/api/v1/tasks" \
  -H "Authorization: Bearer dev-api-key-change-in-production" \
  -H "Content-Type: application/json" \
  -d '{"project_name":"2026年年审","entity_name":"某某公司","period":"2026-01","sample_no":"AP-001"}' | python -m json.tool

# 2) 上传文件（从临时文件）
echo "fake voucher" > /tmp/v.pdf
echo "fake invoice" > /tmp/i.pdf
TASK_ID=$(curl -s -X POST "http://localhost:8000/api/v1/tasks" \
  -H "Authorization: Bearer dev-api-key-change-in-production" \
  -H "Content-Type: application/json" \
  -d '{"sample_no":"AP-002"}' | python -c "import sys,json;print(json.load(sys.stdin)['data']['task_id'])")

curl -s -X POST "http://localhost:8000/api/v1/tasks/$TASK_ID/files" \
  -H "Authorization: Bearer dev-api-key-change-in-production" \
  -F "voucher=@/tmp/v.pdf" \
  -F "attachments=@/tmp/i.pdf" | python -m json.tool

# 3) 启动运行
curl -s -X POST "http://localhost:8000/api/v1/tasks/$TASK_ID/runs" \
  -H "Authorization: Bearer dev-api-key-change-in-production" \
  -H "Content-Type: application/json" \
  -d '{"run_mode":"full"}' | python -m json.tool

# 4) 查询运行状态
RUN_ID=$(curl -s -X POST "http://localhost:8000/api/v1/tasks/$TASK_ID/runs" \
  -H "Authorization: Bearer dev-api-key-change-in-production" \
  -H "Content-Type: application/json" \
  -d '{"run_mode":"full"}' | python -c "import sys,json;print(json.load(sys.stdin)['data']['run_id'])")
sleep 1
curl -s "http://localhost:8000/api/v1/tasks/$TASK_ID/runs/$RUN_ID" \
  -H "Authorization: Bearer dev-api-key-change-in-production" | python -m json.tool
```

Expected: 所有 curl 返回正确 JSON，run status 进度推进。

- [ ] **Step 3: 清理并 Commit**

```bash
rm -f auditflow.db
cd D:/AI/Codex/auditFlow && git add -A && git commit -m "feat: complete foundation — Task/File/Run APIs with tests"
```

---

## Plan A 验收标准

- [ ] `POST /api/v1/tasks` 创建任务，返回 task_id + status=created
- [ ] `GET /api/v1/tasks/{id}` 查询任务详情
- [ ] `GET /api/v1/tasks` 分页列出任务
- [ ] `POST /api/v1/tasks/{id}/files` multipart 上传凭证 + 附件
- [ ] 附件超过 10MB 返回 `ATTACHMENT_FILE_TOO_LARGE`
- [ ] 未上传凭证返回 `VOUCHER_FILE_MISSING`
- [ ] 未上传附件返回 `ATTACHMENT_FILE_MISSING`
- [ ] `GET /api/v1/tasks/{id}/files/{fid}/download` 下载原始文件
- [ ] `POST /api/v1/tasks/{id}/runs` 创建异步运行
- [ ] `GET /api/v1/tasks/{id}/runs/{rid}` 查询运行进度
- [ ] `POST /api/v1/tasks/{id}/runs/{rid}/cancel` 取消运行
- [ ] 未认证返回 401
- [ ] 资源不存在返回对应 4xx
- [ ] 所有响应包含 `request_id` + `timestamp`
- [ ] 10 张数据库表全部创建
- [ ] 文件 SHA-256 计算并入库
- [ ] 15 个测试全部通过

---

**Plan A done.** 下一步：Plan B（AI 识别管线）——接入多模态模型，实现附件分类、单据拆分、结构化提取。
