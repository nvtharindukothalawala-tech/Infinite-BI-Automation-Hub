"""Protected Data Import Center endpoints."""

import logging

from datetime import date

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    UploadFile,
)

from starlette.concurrency import run_in_threadpool

from pydantic import BaseModel

from backend.app.dependencies.security import (
    require_api_access,
)

from src.import_storage import (
    MAX_FILE_BYTES,
    ImportStorageError,
    create_session,
    load_session,
    get_session_directory,
)

from src.import_validation import validate_import


router = APIRouter(
    prefix="/imports",
    tags=["Data Import Center"],
    dependencies=[Depends(require_api_access)],
)

logger = logging.getLogger(__name__)

MAX_REQUEST_BYTES = (
    2 * MAX_FILE_BYTES + 1024 * 1024
)


class ValidationRequest(BaseModel):

    report_date: date


def public_session(metadata):

    return {
        "session_id": metadata["session_id"],
        "status": metadata["status"],
        "created_at_utc": metadata["created_at_utc"],
        "files": metadata["files"],
        "distribution_enabled": False,
        "processing_enabled": False,
    }


@router.post("/upload", status_code=201)
async def upload_import(request: Request):

    length = request.headers.get("content-length")

    if length is None:

        raise HTTPException(
            status_code=411,
            detail="Content-Length is required.",
        )

    try:

        length = int(length)

    except ValueError:

        raise HTTPException(
            status_code=400,
            detail="Invalid request size.",
        ) from None

    if length <= 0 or length > MAX_REQUEST_BYTES:

        raise HTTPException(
            status_code=413,
            detail="Upload exceeds request size limit.",
        )

    content_type = request.headers.get(
        "content-type", ""
    )

    if not content_type.lower().startswith(
        "multipart/form-data"
    ):

        raise HTTPException(
            status_code=415,
            detail="Multipart Excel upload required.",
        )

    received = 0

    async def limited_stream():

        nonlocal received

        async for chunk in request.stream():

            received += len(chunk)

            if received > MAX_REQUEST_BYTES:

                raise HTTPException(
                    status_code=413,
                    detail="Request exceeds upload limit.",
                )

            yield chunk

    from starlette.formparsers import MultiPartParser
    from starlette.datastructures import (
        UploadFile as StarletteUploadFile,
    )

    form = None

    try:

        parser = MultiPartParser(
            request.headers,
            limited_stream(),
            max_files=2,
            max_fields=0,
        )

        form = await parser.parse()

        items = list(form.multi_items())

        if (
            len(items) != 2
            or {key for key, _ in items}
            != {"sales", "returns"}
        ):

            raise HTTPException(
                status_code=422,
                detail="Exactly one sales and one returns file required.",
            )

        sales = form["sales"]
        returns = form["returns"]

        if not all(
            isinstance(file, StarletteUploadFile)
            for file in (sales, returns)
        ):

            raise HTTPException(
                status_code=422,
                detail="Both uploaded items must be files.",
            )

        sales_content = await sales.read(
            MAX_FILE_BYTES + 1
        )

        returns_content = await returns.read(
            MAX_FILE_BYTES + 1
        )

        if (
            len(sales_content) > MAX_FILE_BYTES
            or len(returns_content) > MAX_FILE_BYTES
        ):

            raise HTTPException(
                status_code=413,
                detail="Each Excel file must be 20 MB or smaller.",
            )

        session = await run_in_threadpool(
            create_session,
            sales.filename,
            sales_content,
            returns.filename,
            returns_content,
        )

        return public_session(session)

    except HTTPException:

        raise

    except ImportStorageError:

        raise HTTPException(
            status_code=422,
            detail="Invalid or unsupported Excel files.",
        ) from None

    except OSError:

        logger.error("Import storage unavailable.")

        raise HTTPException(
            status_code=503,
            detail="Import storage unavailable.",
        ) from None

    except Exception:

        logger.error("Upload request rejected.")

        raise HTTPException(
            status_code=400,
            detail="Upload could not be accepted.",
        ) from None

    finally:

        if form is not None:
            await form.close()


@router.get("/{session_id}")
def session_details(session_id: str):

    try:

        return public_session(
            load_session(session_id)
        )

    except ImportStorageError:

        raise HTTPException(
            status_code=404,
            detail="Valid import session not found.",
        ) from None


@router.post("/{session_id}/validate")
def validate_session(
    session_id: str,
    payload: ValidationRequest,
):

    try:

        metadata = load_session(session_id)

        directory = get_session_directory(
            session_id
        )

        result = validate_import(
            directory / "sales.xlsx",
            directory / "returns.xlsx",
            payload.report_date.isoformat(),
        )

        for kind in ("sales", "returns"):

            expected = metadata["files"][kind]["sha256"]

            if result["fingerprints"][kind] != expected:

                raise ImportStorageError(
                    "Source fingerprint mismatch."
                )

        load_session(session_id)

        return {
            "session_id": session_id,
            "validation": result,
            "processing_enabled": False,
        }

    except ImportStorageError:

        raise HTTPException(
            status_code=409,
            detail="Session integrity verification failed.",
        ) from None

    except ValueError:

        raise HTTPException(
            status_code=422,
            detail="Source schema or data validation failed.",
        ) from None

    except OSError:

        raise HTTPException(
            status_code=503,
            detail="Validation resources unavailable.",
        ) from None


@router.post("/{session_id}/confirm")
def confirm_session(session_id: str):

    raise HTTPException(
        status_code=403,
        detail="Import confirmation is not enabled yet.",
    )


@router.post("/{session_id}/process")
def process_session(session_id: str):

    raise HTTPException(
        status_code=403,
        detail="Import processing is not enabled yet.",
    )
