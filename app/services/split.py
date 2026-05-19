from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import get_client
from app.ai.prompts import SPLIT_SYSTEM, SPLIT_SCHEMA
from app.models.file import File
from app.models.document_instance import DocumentInstance

logger = logging.getLogger("auditflow.split")


async def split_into_instances(
    db: AsyncSession,
    task_id: str,
    file_model: File,
    document_shape: str,
    page_images: list[bytes],
) -> list[DocumentInstance]:
    """
    Split a file into individual document instances.
    If single_document, create one instance directly without AI call.
    """
    if document_shape == "single_document":
        inst = DocumentInstance(
            task_id=task_id,
            file_id=file_model.id,
            document_type="",
            instance_index=0,
            page_start=1,
            page_end=len(page_images),
            split_basis="单文件单单据",
            split_confidence=1.0,
        )
        db.add(inst)
        await db.flush()
        return [inst]

    client = get_client()
    user_msg = f"文件 {file_model.file_name} 包含 {len(page_images)} 页，形态为 {document_shape}。请拆分独立单据实例。"

    response = await client.generate(
        system_prompt=SPLIT_SYSTEM,
        user_message=user_msg,
        json_schema=SPLIT_SCHEMA,
        images=page_images,
    )

    instances: list[DocumentInstance] = []

    if response.structured_output:
        docs = response.structured_output.get("documents", [])
        for i, doc in enumerate(docs):
            conf = doc.get("confidence", {})
            if isinstance(conf, dict):
                conf_val = conf.get("overall", 0.8)
            else:
                conf_val = 0.8

            inst = DocumentInstance(
                task_id=task_id,
                file_id=file_model.id,
                document_type=doc.get("document_type", ""),
                instance_index=i,
                page_start=doc.get("page_start", 1),
                page_end=doc.get("page_end", len(page_images)),
                split_basis=doc.get("split_basis", ""),
                split_confidence=conf_val,
            )
            db.add(inst)
            instances.append(inst)

    if not instances:
        inst = DocumentInstance(
            task_id=task_id,
            file_id=file_model.id,
            document_type="",
            instance_index=0,
            page_start=1,
            page_end=len(page_images),
            split_basis="拆分失败，作为整体",
            split_confidence=0.0,
        )
        db.add(inst)
        instances.append(inst)

    await db.flush()
    logger.info(f"Split {file_model.file_name} into {len(instances)} instance(s)")
    return instances
