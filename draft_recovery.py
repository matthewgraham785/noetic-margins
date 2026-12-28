import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

import paper_library as library


FIELDS = {
    "notes": {"notes"},
    "discovery": {
        key for key, _ in library.DISCOVERY_QUESTIONS
    },
    "journal": {
        key for key, _ in library.READING_QUESTIONS
    },
    "review": {
        key for key, _ in library.REVIEW_QUESTIONS
    },
}


def draft_folder():
    return Path(library.PROJECT_DIR) / "drafts"


def draft_path(paper_id, editor):
    library.validate_paper_ids([{"paper_id": paper_id}])

    if not isinstance(editor, str) or editor not in FIELDS:
        raise ValueError("Unknown draft editor.")

    return draft_folder() / f"{paper_id}-{editor}.json"
def journal_recovery_id(draft):
    if draft.get("editor") != "journal":
        raise ValueError(
            "Expected a journal recovery draft."
        )

    if "recovery_id" in draft:
        return draft["recovery_id"]

    identity = json.dumps(
        {
            "paper_id": draft["paper_id"],
            "updated_at": draft["updated_at"],
            "answers": draft["answers"]
        },
        sort_keys=True,
        ensure_ascii=False
    )

    return str(uuid5(NAMESPACE_URL, identity))


def journal_already_saved(paper, draft):
    if draft.get("editor") != "journal":
        return False

    if paper.get("paper_id") != draft.get("paper_id"):
        return False

    recovery_id = journal_recovery_id(draft)

    return any(
        isinstance(entry, dict)
        and entry.get("recovery_id") == recovery_id
        for entry in paper.get("reading_journal", [])
    )

def validate_draft(draft):
    if not isinstance(draft, dict):
        raise ValueError("Expected a draft record.")

    version = draft.get("version")

    if type(version) is not int or version != 1:
        raise ValueError("Unsupported draft version.")

    editor = draft.get("editor")
    path = draft_path(draft.get("paper_id"), editor)

    if not isinstance(draft.get("title"), str):
        raise ValueError("Invalid paper title.")

    timestamp = draft.get("updated_at")

    if (
        not isinstance(timestamp, str)
        or datetime.fromisoformat(timestamp).tzinfo is None
    ):
        raise ValueError(
            "Expected a timestamp with a time zone."
        )

    if "recovery_id" in draft:
        recovery_id = draft["recovery_id"]

        try:
            identifier = (
                UUID(recovery_id)
                if isinstance(recovery_id, str)
                else None
            )

        except ValueError:
            identifier = None

        if (
            identifier is None
            or identifier.version not in (4, 5)
            or str(identifier) != recovery_id
            or editor != "journal"
        ):
            raise ValueError(
                "Invalid journal recovery identifier."
            )

    for key in ("original", "answers"):
        values = draft.get(key)

        if (
            not isinstance(values, dict)
            or set(values) != FIELDS[editor]
        ):
            raise ValueError(f"Unexpected fields in {key}.")

        if not all(
            isinstance(value, str)
            for value in values.values()
        ):
            raise ValueError(f"Expected text in {key}.")

    return path


def read_draft(path):
    with path.open("rb") as file:
        draft = json.load(file)

    if validate_draft(draft) != path:
        raise ValueError(
            "Draft identity does not match its filename."
        )

    return draft


def list_drafts():
    drafts = []
    problems = []
    folder = draft_folder()

    if not folder.exists():
        return drafts, problems

    for path in folder.glob("*.json"):
        try:
            drafts.append(read_draft(path))

        except (OSError, ValueError, RecursionError) as error:
            problems.append((path.name, str(error)))

    return drafts, problems


def check_current(path, expected):
    if read_draft(path) != expected:
        raise ValueError(
            "The draft changed. Reload it before continuing."
        )


def save_draft(paper, editor, original, answers, previous=None):
    draft = {
        "version": 1,
        "paper_id": paper.get("paper_id"),
        "title": paper.get("title"),
        "editor": editor,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "original": original,
        "answers": answers,
    }

    if editor == "journal":
        if previous is not None:
            draft["recovery_id"] = journal_recovery_id(
                previous
            )
        else:
            draft["recovery_id"] = str(uuid4())

    path = validate_draft(draft)

    draft["original"] = original.copy()
    draft["answers"] = answers.copy()

    data = json.dumps(
        draft,
        ensure_ascii=False,
        indent=2
    ).encode("utf-8")

    path.parent.mkdir(exist_ok=True)

    if previous is None:
        library.write_verified(path, data)

    else:
        if draft["original"] != previous["original"]:
            raise ValueError(
                "The original answers changed."
            )

        library.write_verified(
            path,
            data,
            lambda: check_current(path, previous)
        )

    return draft


def delete_draft(draft):
    path = validate_draft(draft)

    check_current(path, draft)

    path.unlink()
