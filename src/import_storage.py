"""Isolated storage for local Excel import sessions."""

import json
import shutil
import zipfile

from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4, UUID
from io import BytesIO

from openpyxl import load_workbook

from src.import_validation import fingerprint


ROOT = Path(__file__).resolve().parents[1]

IMPORTS_DIR = ROOT / "data" / "imports"

MAX_FILE_BYTES = 20 * 1024 * 1024

MAX_UNCOMPRESSED_BYTES = 150 * 1024 * 1024

MAX_ARCHIVE_ENTRIES = 1000


class ImportStorageError(ValueError):
    """Raised when an uploaded file is unsafe or invalid."""


def validate_excel(filename, content):

    if not isinstance(filename, str):
        raise ImportStorageError("Invalid filename.")

    if (
        "/" in filename
        or "\\" in filename
        or ":" in filename
        or any(ord(char) < 32 for char in filename)
        or len(filename) > 200
    ):
        raise ImportStorageError("Unsafe filename.")

    if Path(filename).suffix.lower() != ".xlsx":
        raise ImportStorageError(
            "Only .xlsx files are accepted."
        )

    if not content:
        raise ImportStorageError("Uploaded file is empty.")

    if len(content) > MAX_FILE_BYTES:
        raise ImportStorageError(
            "File exceeds the 20 MB limit."
        )

    try:

        with zipfile.ZipFile(BytesIO(content)) as archive:

            entries = archive.infolist()

            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise ImportStorageError(
                    "Too many Excel archive entries."
                )

            total_size = sum(
                entry.file_size for entry in entries
            )

            if total_size > MAX_UNCOMPRESSED_BYTES:
                raise ImportStorageError(
                    "Excel archive exceeds safety limits."
                )

            names = archive.namelist()

            if len(names) != len(set(names)):
                raise ImportStorageError(
                    "Duplicate archive entries detected."
                )

            for entry in entries:

                name = entry.filename

                if (
                    name.startswith(("/", "\\"))
                    or ".." in name.replace("\\", "/").split("/")
                    or ":" in name
                ):
                    raise ImportStorageError(
                        "Unsafe Excel archive entry."
                    )

                if entry.flag_bits & 1:
                    raise ImportStorageError(
                        "Encrypted Excel archives are not supported."
                    )

            lowered = [name.lower() for name in names]

            if any(
                "vbaproject.bin" in name
                or name.startswith("xl/externallinks/")
                or name.startswith("xl/embeddings/")
                for name in lowered
            ):
                raise ImportStorageError(
                    "Unsupported embedded or external content."
                )

            if (
                "[Content_Types].xml" not in names
                or "xl/workbook.xml" not in names
            ):
                raise ImportStorageError(
                    "Invalid Excel workbook structure."
                )

    except zipfile.BadZipFile as error:

        raise ImportStorageError(
            "Uploaded file is not a valid Excel workbook."
        ) from error

    try:

        workbook = load_workbook(
            BytesIO(content),
            read_only=True,
            data_only=True,
            keep_links=False,
        )

        try:

            if "Report" not in workbook.sheetnames:
                raise ImportStorageError(
                    "Required Report worksheet is missing."
                )

        finally:
            workbook.close()

    except ImportStorageError:
        raise

    except Exception as error:

        raise ImportStorageError(
            "Excel workbook could not be opened."
        ) from error


def create_session(
    sales_filename,
    sales_content,
    returns_filename,
    returns_content,
    imports_dir=IMPORTS_DIR,
):

    validate_excel(sales_filename, sales_content)
    validate_excel(returns_filename, returns_content)

    if sales_content == returns_content:
        raise ImportStorageError(
            "Sales and returns files must be different."
        )

    imports_dir = Path(imports_dir)

    imports_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    session_id = uuid4().hex

    directory = imports_dir / session_id

    directory.mkdir(exist_ok=False)

    try:

        sales_path = directory / "sales.xlsx"

        returns_path = directory / "returns.xlsx"

        sales_path.write_bytes(sales_content)

        returns_path.write_bytes(returns_content)

        metadata = {
            "schema_version": 1,
            "session_id": session_id,
            "created_at_utc": datetime.now(
                timezone.utc
            ).isoformat(timespec="seconds"),
            "status": "UPLOADED",
            "files": {
                "sales": {
                    "original_name": sales_filename,
                    "stored_name": "sales.xlsx",
                    "size_bytes": len(sales_content),
                    "sha256": fingerprint(sales_path),
                },
                "returns": {
                    "original_name": returns_filename,
                    "stored_name": "returns.xlsx",
                    "size_bytes": len(returns_content),
                    "sha256": fingerprint(returns_path),
                },
            },
            "distribution_enabled": False,
        }

        (directory / "session.json").write_text(
            json.dumps(metadata, indent=4),
            encoding="utf-8",
        )

        return metadata

    except Exception:

        shutil.rmtree(directory, ignore_errors=True)

        raise


def get_session_directory(
    session_id,
    imports_dir=IMPORTS_DIR,
):

    try:

        parsed = UUID(session_id)

    except (ValueError, TypeError, AttributeError) as error:

        raise ImportStorageError(
            "Invalid session identifier."
        ) from error

    if parsed.hex != session_id:

        raise ImportStorageError(
            "Invalid session identifier format."
        )

    root = Path(imports_dir).resolve()

    directory = root / session_id

    if directory.is_symlink():

        raise ImportStorageError(
            "Unsafe session directory."
        )

    if not directory.is_dir():

        raise ImportStorageError(
            "Import session not found."
        )

    if directory.resolve().parent != root:

        raise ImportStorageError(
            "Unsafe session path."
        )

    return directory


def load_session(
    session_id,
    imports_dir=IMPORTS_DIR,
):

    directory = get_session_directory(
        session_id,
        imports_dir,
    )

    metadata_path = directory / "session.json"

    if metadata_path.is_symlink():

        raise ImportStorageError(
            "Unsafe session metadata."
        )

    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    if metadata["session_id"] != session_id:

        raise ImportStorageError(
            "Session identity mismatch."
        )

    for kind in ("sales", "returns"):

        path = directory / f"{kind}.xlsx"

        expected = metadata["files"][kind]

        if path.is_symlink() or not path.is_file():

            raise ImportStorageError(
                f"{kind}: source file unavailable."
            )

        if path.stat().st_size != expected["size_bytes"]:

            raise ImportStorageError(
                f"{kind}: file size changed."
            )

        if fingerprint(path) != expected["sha256"]:

            raise ImportStorageError(
                f"{kind}: file integrity check failed."
            )

    return metadata
