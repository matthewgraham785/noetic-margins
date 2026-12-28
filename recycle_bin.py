import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import paper_library as library


RECORD_VERSION = 1


def recycle_bin_folder():
    return Path(library.PROJECT_DIR) / "recycle_bin"


def validate_record_id(record_id):
    try:
        identifier = (
            UUID(record_id)
            if isinstance(record_id, str)
            else None
        )

    except ValueError:
        identifier = None

    if (
        identifier is None
        or identifier.version != 4
        or str(identifier) != record_id
    ):
        raise ValueError(
            "Invalid recycle bin record ID."
        )


def record_path(record_id):
    validate_record_id(record_id)

    return (
        recycle_bin_folder()
        / f"record-{record_id}.json"
    )


def validate_record(record):
    if not isinstance(record, dict):
        raise ValueError(
            "Expected a recycle bin record."
        )

    version = record.get("version")

    if (
        type(version) is not int
        or version != RECORD_VERSION
    ):
        raise ValueError(
            "Unsupported recycle bin record version."
        )

    path = record_path(record.get("record_id"))

    deleted_at = record.get("deleted_at")

    if not isinstance(deleted_at, str):
        raise ValueError(
            "Missing deletion timestamp."
        )

    try:
        timestamp = datetime.fromisoformat(deleted_at)

    except ValueError as error:
        raise ValueError(
            "Invalid deletion timestamp."
        ) from error

    if timestamp.tzinfo is None:
        raise ValueError(
            "Deletion timestamp must include a time zone."
        )

    paper = record.get("paper")

    if not isinstance(paper, dict):
        raise ValueError(
            "Recycle bin record is missing its paper."
        )

    if "paper_id" not in paper:
        raise ValueError(
            "A recycled paper must have a permanent paper ID."
        )

    library.prepare_library([paper])

    return path


def create_record(paper):
    record = {
        "version": RECORD_VERSION,
        "record_id": str(uuid4()),
        "deleted_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "paper": deepcopy(paper)
    }

    validate_record(record)

    return record


def read_record(path):
    path = Path(path)
    folder = recycle_bin_folder()

    if (
        path.parent != folder
        or folder.is_symlink()
        or folder.is_junction()
        or path.is_symlink()
    ):
        raise ValueError(
            "Unexpected recycle bin file location."
        )

    with path.open("rb") as file:
        record = json.load(file)

    if validate_record(record) != path:
        raise ValueError(
            "Recycle bin record ID does not match "
            "its filename."
        )

    return record


def save_record(record):
    path = validate_record(record)
    folder = recycle_bin_folder()

    if folder.is_symlink() or folder.is_junction():
        raise ValueError(
            "Cannot save to a linked recycle bin folder."
        )

    data = json.dumps(
        record,
        ensure_ascii=False,
        indent=4,
        allow_nan=False
    ).encode("utf-8")

    if json.loads(data) != record:
        raise ValueError(
            "Recycle bin record cannot be saved "
            "without changing its data."
        )

    folder.mkdir(exist_ok=True)

    library.write_verified(path, data)

    saved_record = read_record(path)

    if saved_record != record:
        raise OSError(
            "Recycle bin verification failed."
        )

    return saved_record


def get_record_metadata(record):
    path = validate_record(record)
    paper = record["paper"]

    deleted_at = datetime.fromisoformat(
        record["deleted_at"]
    )

    pdf_path = paper.get("pdf_path") or ""

    if not pdf_path:
        pdf_status = "Not attached"

    else:
        try:
            attachment = Path(pdf_path)

            if not attachment.is_absolute():
                attachment = (
                    Path(library.PROJECT_DIR)
                    / attachment
                )

            pdf_status = (
                "Available"
                if attachment.is_file()
                else "Missing"
            )

        except (OSError, ValueError):
            pdf_status = "Unavailable"

    return {
        "record_id": record["record_id"],
        "paper_id": paper["paper_id"],
        "title": paper["title"],
        "author": paper["author"],
        "publication_year": paper["publication_year"],
        "status": paper["status"],
        "deleted_at": deleted_at,
        "pdf_status": pdf_status,
        "journal_entries": len(
            paper.get("reading_journal", [])
        ),
        "size": path.stat().st_size,
        "filename": path.name
    }


def list_records():
    records = []
    problems = []

    folder = recycle_bin_folder()

    if not folder.exists():
        return records, problems

    if folder.is_symlink() or folder.is_junction():
        raise ValueError(
            "Cannot inspect a linked recycle bin folder."
        )

    for path in folder.glob("*.json"):
        try:
            record = read_record(path)
            records.append(record)

        except (
            OSError, ValueError, RecursionError
        ) as error:
            problems.append(
                (path.name, str(error))
            )

    records.sort(
        key=lambda record: datetime.fromisoformat(
            record["deleted_at"]
        ),
        reverse=True
    )

    return records, problems

def move_to_recycle_bin(papers, record):
    path = validate_record(record)

    expected = library.prepare_library(papers)
    current = library.prepare_library(
        library.load_papers()
    )

    if current != expected:
        raise ValueError(
            "The library changed on disk. "
            "Reload it before moving this paper."
        )

    paper = record["paper"]
    paper_id = paper["paper_id"]

    selected = next(
        (
            item for item in current
            if item.get("paper_id") == paper_id
        ),
        None
    )

    if selected is None:
        raise ValueError(
            "The selected paper is no longer available."
        )

    original = library.prepare_library([paper])[0]

    if selected != original:
        raise ValueError(
            "The selected paper has changed. "
            "Reload it before continuing."
        )

    if path.exists():
        if read_record(path) != record:
            raise ValueError(
                "The existing recycle bin record "
                "does not match this operation."
            )

    else:
        save_record(record)

    remaining = [
        item for item in current
        if item.get("paper_id") != paper_id
    ]

    try:
        if library.prepare_library(
            library.load_papers()
        ) != expected:
            raise ValueError(
                "The library changed during the move."
            )

        if read_record(path) != record:
            raise ValueError(
                "The recovery record changed during the move."
            )

        library.save_papers(
            remaining,
            backup_type="protected"
        )

    except (OSError, ValueError, RecursionError) as error:
        raise OSError(
            "The library update could not be completed. "
            "A recovery record was created and preserved.\n\n"
            f"{error}"
        ) from error

    papers[:] = remaining

def get_restore_details(papers, record):
    validate_record(record)

    active = library.prepare_library(papers)
    recycled = library.prepare_library(
        [record["paper"]]
    )[0]

    existing = next(
        (
            paper for paper in active
            if paper.get("paper_id")
            == recycled["paper_id"]
        ),
        None
    )

    duplicate, match_type = library.find_duplicate_paper(
        active,
        recycled
    )

    metadata = get_record_metadata(record)

    differences = {}

    if existing is not None:
        fields = set(existing) | set(recycled)

        for key in sorted(fields):
            if key == "paper_id":
                continue

            if existing.get(key) != recycled.get(key):
                differences[key] = {
                    "active": existing.get(key),
                    "recycled": recycled.get(key)
                }

    return {
        "existing": existing,
        "duplicate": duplicate,
        "match_type": match_type,
        "differences": differences,
        "pdf_status": metadata["pdf_status"],
        "can_restore_original": existing is None
    }


def restore_record(
    papers,
    record,
    *,
    as_copy=False,
    allow_duplicate=False
):
    path = validate_record(record)

    if read_record(path) != record:
        raise ValueError(
            "The recycle bin record has changed."
        )

    expected = library.prepare_library(papers)

    current = library.prepare_library(
        library.load_papers()
    )

    if current != expected:
        raise ValueError(
            "The active library has changed. "
            "Reload it before restoring this paper."
        )

    details = get_restore_details(current, record)

    if details["existing"] is not None and not as_copy:
        raise ValueError(
            "A paper with this permanent ID already exists. "
            "Restore as a separate copy instead."
        )

    if (
        details["duplicate"] is not None
        and not allow_duplicate
    ):
        raise ValueError(
            "A possible duplicate requires confirmation."
        )

    restored = deepcopy(record["paper"])

    if as_copy:
        restored["paper_id"] = str(uuid4())

        if restored.get("doi"):
            restored["doi"] = library.normalize_doi(
                restored["doi"]
            )

    updated = library.prepare_library(
        current + [restored]
    )

    if read_record(path) != record:
        raise ValueError(
            "The recycle bin record changed during restoration."
        )

    if library.prepare_library(
        library.load_papers()
    ) != expected:
        raise ValueError(
            "The active library changed during restoration."
        )

    library.save_papers(
        updated,
        backup_type="protected"
    )

    papers[:] = updated

    result = {
        "paper": updated[-1],
        "as_copy": as_copy,
        "record_removed": False,
        "warning": None
    }

    try:
        if read_record(path) != record:
            raise ValueError(
                "The recycle bin record changed after saving."
            )

        path.unlink()
        result["record_removed"] = True

    except (
        OSError, ValueError, RecursionError
    ) as error:
        result["warning"] = (
            "The paper was restored successfully, "
            "but its recycle bin record could not be removed. "
            "Do not repeat the restoration.\n\n"
            f"{error}"
        )

    return result

RETENTION_DAYS = (0, 30, 60, 90, 180, 365)


def permanently_delete_record(record):
    path = validate_record(record)

    if read_record(path) != record:
        raise ValueError(
            "The recycle bin record has changed. "
            "Refresh before continuing."
        )

    path.unlink()


def delete_records(records):
    result = {
        "removed": [],
        "errors": []
    }

    for record in records:
        try:
            permanently_delete_record(record)

            result["removed"].append(
                record["record_id"]
            )

        except (
            OSError, ValueError, RecursionError
        ) as error:
            result["errors"].append(
                f"{record['record_id']}: {error}"
            )

    return result


def get_expiration_candidates(days):
    if type(days) is not int or days not in RETENTION_DAYS:
        raise ValueError(
            "Invalid recycle bin retention period."
        )

    if days == 0:
        return []

    active_path = Path(library.PROJECT_DIR) / "papers.json"

    if not active_path.is_file():
        raise ValueError(
            "Cannot verify the active library."
        )

    active = library.prepare_library(
        library.load_papers()
    )

    if any("paper_id" not in paper for paper in active):
        raise ValueError(
            "The active library contains papers without IDs."
        )

    active_ids = {
        paper["paper_id"]
        for paper in active
    }

    records, problems = list_records()

    now = datetime.now(timezone.utc)
    candidates = []

    for record in records:
        paper_id = record["paper"]["paper_id"]

        if paper_id in active_ids:
            continue

        deleted_at = datetime.fromisoformat(
            record["deleted_at"]
        )

        age = now - deleted_at

        if age.days >= days:
            candidates.append(record)

    return candidates


def run_expiration(days):
    candidates = get_expiration_candidates(days)

    result = {
        "removed": [],
        "errors": []
    }

    for record in candidates:
        try:
            active_path = (
                Path(library.PROJECT_DIR) / "papers.json"
            )

            if not active_path.is_file():
                raise ValueError(
                    "The active library is unavailable."
                )

            active = library.prepare_library(
                library.load_papers()
            )

            if any(
                "paper_id" not in paper
                for paper in active
            ):
                raise ValueError(
                    "Cannot verify all active paper IDs."
                )

            if any(
                paper["paper_id"]
                == record["paper"]["paper_id"]
                for paper in active
            ):
                continue

            permanently_delete_record(record)

            result["removed"].append(
                record["record_id"]
            )

        except (
            OSError, ValueError, RecursionError
        ) as error:
            result["errors"].append(str(error))
            break

    return result

def get_recycle_bin_stats():
    records, problems = list_records()

    total_size = 0
    total_journal_entries = 0
    available_pdfs = 0
    missing_pdfs = 0

    for record in records:
        metadata = get_record_metadata(record)

        total_size += metadata["size"]

        total_journal_entries += metadata[
            "journal_entries"
        ]

        if metadata["pdf_status"] == "Available":
            available_pdfs += 1

        elif metadata["pdf_status"] == "Missing":
            missing_pdfs += 1

    return {
        "total_records": len(records),
        "total_size": total_size,
        "journal_entries": total_journal_entries,
        "available_pdfs": available_pdfs,
        "missing_pdfs": missing_pdfs,
        "unreadable_records": len(problems)
    }