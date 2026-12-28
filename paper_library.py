import json
import re
import os
import sys
import warnings
from pathlib import Path
from tempfile import NamedTemporaryFile
from copy import deepcopy
from datetime import datetime
from uuid import UUID, uuid4
from pypdf import PdfReader

def get_data_directory():
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")

        if not local_app_data:
            raise OSError("Windows application data folder is unavailable.")

        data_directory = Path(local_app_data) / "Noetic Margins"

        data_directory.mkdir(parents=True, exist_ok=True)

        (data_directory / "pdfs").mkdir(exist_ok=True)

        return str(data_directory)

    return os.path.dirname(os.path.abspath(__file__))


PROJECT_DIR = get_data_directory()

READING_QUESTIONS = [
    ("reading_progress", "What page or section are you on? "),
    ("learned", "What have you learned so far? "),
    ("questions", "What questions have come up? "),
    ("investigate", "What concepts need further investigation? "),
    ("important_passages", "Any important passages or references? "),
    ("next_steps", "Where should you resume reading? ")
]

DISCOVERY_QUESTIONS = [
    ("discovery_interest", "Why are you interested in this paper? "),
    ("discovery_expectations", "What do you hope to learn? "),
    ("discovery_connection", "How might this connect to your research interests? ")
]

DISCOVERY_FIELDS = [
    ("discovery_interest", "Initial Interest"),
    ("discovery_expectations", "Learning Expectations"),
    ("discovery_connection", "Potential Research Connection")
]

REVIEW_QUESTIONS = [
    ("research_problem", "What problem is this paper trying to solve? "),
    ("why_it_matters", "Why does this problem matter? "),
    ("main_finding", "What is the main finding? "),
    ("connection_to_interests", "How does this connect to your interests? "),
    ("future_research", "What future research did the paper mention? "),
    ("questions", "What questions did this paper make you ask? "),
    ("ideas_sparked", "What ideas did this paper spark? "),
    ("one_sentence_takeaway", "What is your one-sentence takeaway? ")
]

RESEARCH_FIELDS = [
    ("research_problem", "Research Problem"),
    ("why_it_matters", "Why It Matters"),
    ("main_finding", "Main Finding"),
    ("connection_to_interests", "Connection to Interests"),
    ("future_research", "Future Research"),
    ("questions", "Questions"),
    ("ideas_sparked", "Ideas Sparked"),
    ("one_sentence_takeaway", "One-Sentence Takeaway")
]

def display_paper_list(papers):
    for index, paper in enumerate(papers):
        print(f"{index + 1}. {paper['title']} by {paper['author']}")

def display_reading_journal(paper):
    journal = paper.get("reading_journal", [])

    if not journal:
        return

    print("Reading Journal")
    print("-" * 30)

    for number, entry in enumerate(journal, start=1):
        timestamp = entry.get("timestamp", "Unknown")
        print(f"Entry {number} - {timestamp.replace('T', ' ')}")

        for field_key, question_text in READING_QUESTIONS:
            answer = entry.get(field_key, "")

            if answer:
                label = field_key.replace("_", " ").title()
                print(f"{label}: {answer}")

        print()

def display_paper(paper):
    status_message = get_status_message(paper['status'])
    notes = paper.get("notes", "")
    tags = get_paper_tags(paper)
    print("Paper Info")
    print(f"Title: {paper['title']}")
    print(f"Author: {paper['author']}")
    print(f"Publication Year: {paper['publication_year']}")
    print(f"Date Added: {paper.get('date_added', 'Unknown')}")
    print(f"DOI: {paper.get('doi') or 'Not provided'}")
    print(f"Source URL: {paper.get('source_url') or 'Not provided'}")
    print(f"Tags: {', '.join(tags)}")
    print(f"Status: {paper['status']} - {status_message}")
    print(f"Reading Message: {status_message}")
    pdf_path = paper.get("pdf_path", "")
    print(f"PDF Path: {pdf_path}")

    if pdf_file_exists(pdf_path):
        print("PDF File: Found")
    else:
        print("PDF File: Not Found")
    print()
    print("Paper Discovery")
    for field_key, field_label in DISCOVERY_FIELDS:
        print(f"{field_label}: {paper.get(field_key, '')}")
    print()
    display_reading_journal(paper)
    print("Research Notes")
    for field_key, field_label in RESEARCH_FIELDS:
        print(f"{field_label}: {paper.get(field_key, '')}")
    print(f"Notes: {notes}")
    print("-" * 30)

def choose_paper(papers, action_description):
    if len(papers) == 0:
        print("Your library is empty.")
        return None

    display_paper_list(papers)

    choice_text = input(f"Enter the number of the paper you want to {action_description}, or press Enter to return to menu: ").strip()

    if choice_text == "":
        return None
    
    if choice_text.isdigit():
        choice = int(choice_text)
        index = choice - 1

        if index >= 0 and index < len(papers):
            return papers[index]
        else:
            print("That paper number does not exist.")
            return None
    else:
        print("Please enter a number.")
        return None

def choose_papers_for_export(papers):
    if not papers:
        print("Your library is empty.")
        return []

    display_paper_list(papers)

    choice_text = input(
        "Enter paper numbers separated by commas, 'all', or press Enter to cancel: "
    ).strip().lower()

    if not choice_text:
        return []

    if choice_text == "all":
        return papers.copy()

    selected_papers = []
    selected_indexes = set()

    for choice in choice_text.split(","):
        choice = choice.strip()

        try:
            index = int(choice) - 1
        except ValueError:
            print("Please enter valid paper numbers.")
            return []

        if index < 0 or index >= len(papers):
            print("That paper number does not exist.")
            return []

        if index not in selected_indexes:
            selected_papers.append(papers[index])
            selected_indexes.add(index)

    return selected_papers    

def confirm_action(message):
    answer = input(message).strip().lower()
    return answer == "yes"

def normalize_doi(doi):
    doi = doi.strip().lower()

    prefixes = (
        "https://doi.org/",
        "http://doi.org/",
        "https://dx.doi.org/",
        "http://dx.doi.org/",
        "doi:"
    )

    for prefix in prefixes:
        if doi.startswith(prefix):
            doi = doi.removeprefix(prefix)
            break

    return doi.strip()

def find_duplicate_doi(papers, doi):
    normalized_doi = normalize_doi(doi)

    if not normalized_doi:
        return None

    for paper in papers:
        existing_doi = normalize_doi(paper.get("doi", ""))

        if existing_doi == normalized_doi:
            return paper

    return None

def find_duplicate_title(papers, title, publication_year):
    normalized_title = title.strip().lower()

    if not normalized_title:
        return None

    for paper in papers:
        existing_title = paper.get("title", "").strip().lower()

        if (
            existing_title == normalized_title
            and paper.get("publication_year") == publication_year
        ):
            return paper

    return None

def find_duplicate_paper(papers, new_paper):
    duplicate = find_duplicate_doi(
        papers,
        new_paper.get("doi", "")
    )

    if duplicate is not None:
        return duplicate, "doi"

    duplicate = find_duplicate_title(
        papers,
        new_paper["title"],
        new_paper["publication_year"]
    )

    if duplicate is not None:
        return duplicate, "title"

    return None, None

def confirm_duplicate_paper(papers, new_paper):
    duplicate, match_type = find_duplicate_paper(papers, new_paper)

    if duplicate is None:
        return True

    if match_type == "doi":
        print("A paper with this DOI already exists.")
    elif match_type == "title":
        print("A paper with the same title and publication year already exists.")

    print(f"Title: {duplicate['title']}")
    print(f"Author: {duplicate['author']}")
    print(f"Publication Year: {duplicate['publication_year']}")
    print(f"DOI: {duplicate.get('doi') or 'Not provided'}")

    return confirm_action("Would you still like to add this paper? (yes/no): ")

def clean_pdf_path(pdf_path):
    return pdf_path.strip().strip('"')      

def pdf_file_exists(pdf_path):
    if pdf_path == "":
        return False

    if not os.path.isabs(pdf_path):
        pdf_path = os.path.join(PROJECT_DIR, pdf_path)

    return os.path.isfile(pdf_path)

def display_library(papers):
    paper = choose_paper(papers, "view")

    if paper is None:
        return

    display_paper(paper)

def get_publication_year(): 
    
    while True:
        year_text = input("Enter publication year: ").strip()
        if (
            year_text.isascii()
            and year_text.isdigit()
            and len(year_text) <= 4
        ):
            year = int(year_text)

            if year > 0:
                return year

        print("Enter a year from 1 to 9999.")

def get_status():
    allowed_statuses = ["read", "reading", "to read"]            
    while True:
        status = input("Enter paper status (read, reading, to read): ").strip().lower()
        if status in allowed_statuses:
            return status
        else:
            print("Please enter: to read, reading, or read.")

def create_paper():
    new_title = input("Enter paper title, or press Enter to cancel: ").strip()
    if not new_title:
        print("Paper creation canceled.")
        return None
    
    new_author = input("Enter paper author: ") 
    new_publication_year = get_publication_year()
    new_tags = get_tags()
    new_status = get_status()
    new_notes = input("Enter notes, or press Enter to skip: ").strip()
    new_pdf_path = input("Enter PDF file path, or press Enter to skip: ")
    new_pdf_path = clean_pdf_path(new_pdf_path)
    new_doi = normalize_doi(input("Enter DOI, or press Enter to skip: "))
    new_source_url = input("Enter source URL, or press Enter to skip: ").strip()
    

    new_paper = {    
        "title": new_title,
        "author": new_author,
        "publication_year": new_publication_year,
        "date_added": datetime.now().date().isoformat(),
        "tags": new_tags,
        "status": new_status,
        "notes": new_notes,
        "pdf_path": new_pdf_path,
        "doi": new_doi,
        "source_url": new_source_url
    }

    return new_paper

def get_status_message(status):
    if status == "read":
        return "You have read this paper."
    elif status == "reading":
        return "You are currently reading this paper."
    else:
        return "You have not read this paper yet."
    
def get_tags():
    tag_text = input("Enter paper tags (comma separated): ").strip()

    if tag_text == "":
        return []
    
    tags = tag_text.split(",")

    cleaned_tags = []

    for tag in tags:
        cleaned_tags.append(tag.strip())

    return cleaned_tags

def get_paper_tags(paper):
    tags = paper.get("tags")

    if tags is None:
        old_tag = paper.get("tag", "")

        if isinstance(old_tag, list):
            tags = old_tag
        else:
            tags = [old_tag]

    return tags

# Storage functions

def format_paper_for_export(paper):
    tags = get_paper_tags(paper)

    lines = [
        f"## {paper['title']}",
        "",
        f"- **Author:** {paper['author']}",
        f"- **Publication Year:** {paper['publication_year']}",
        f"- **Date Added:** {paper.get('date_added', 'Unknown')}",
        f"- **DOI:** {paper.get('doi') or 'Not provided'}",
        f"- **Source URL:** {paper.get('source_url') or 'Not provided'}",
        f"- **Reading Status:** {paper.get('status') or 'Not specified'}",
        f"- **Tags:** {', '.join(tags)}",
        ""
    ]

    lines.append("### Paper Discovery")
    lines.append("")

    for field_key, field_label in DISCOVERY_FIELDS:
        answer = paper.get(field_key, "")

        if answer:
            lines.append(f"- **{field_label}:** {answer}")

    journal = paper.get("reading_journal", [])

    if journal:
        lines.append("")
        lines.append("### Reading Journal")

        for number, entry in enumerate(journal, start=1):
            timestamp = entry.get("timestamp", "Unknown")

            lines.append("")
            lines.append(f"#### Entry {number} - {timestamp.replace('T', ' ')}")
            lines.append("")

            for field_key, question_text in READING_QUESTIONS:
                answer = entry.get(field_key, "")

                if answer:
                    label = field_key.replace("_", " ").title()
                    lines.append(f"- **{label}:** {answer}")

    lines.append("")
    lines.append("### Research Notes")
    lines.append("")

    for field_key, field_label in RESEARCH_FIELDS:
        answer = paper.get(field_key, "")

        if answer:
            lines.append(f"- **{field_label}:** {answer}")

    notes = paper.get("notes", "")

    if notes:
        lines.append(f"- **Personal Notes:** {notes}")

    lines.append("")

    return "\n".join(lines)

def export_for_chatgpt(papers):
    selected_papers = choose_papers_for_export(papers)

    if not selected_papers:
        return

    try:
        export_path = save_chatgpt_export(selected_papers)
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Export failed: {error}")
        return

    print(f"Successfully exported {len(selected_papers)} papers.")
    print(f"Saved to: {export_path}")


def save_chatgpt_export(selected_papers, export_path=None):
    if not selected_papers:
        raise ValueError("Select at least one paper to export.")

    if export_path is None:
        export_dir = os.path.join(PROJECT_DIR, "exports")

        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        filename = f"research-{timestamp}.md"

        export_path = os.path.join(export_dir, filename)

    export_path = os.path.abspath(export_path)
    export_dir = os.path.dirname(export_path)

    if not export_path.lower().endswith(".md"):
        raise ValueError("Exports must be Markdown files.")

    temp_path = export_path + ".tmp"
    temp_created = False

    try:
        os.makedirs(export_dir, exist_ok=True)

        with open(temp_path, "x", encoding="utf-8") as file:
            temp_created = True
            file.write("# Research Workspace Export\n\n")
            file.write(f"Total papers: {len(selected_papers)}\n\n")

            for paper in selected_papers:
                file.write(format_paper_for_export(paper))
                file.write("\n---\n\n")

        os.replace(temp_path, export_path)

    except (OSError, KeyError, TypeError, ValueError):
        if temp_created:
            try:
                os.remove(temp_path)
            except OSError:
                pass

        raise

    return export_path

TEMPORARY_FILE_CATEGORIES = {
    "library": "Active Library",
    "backup": "Library Backup",
    "draft": "Recovery Draft",
    "recycle": "Recycle Bin",
    "export": "Research Export",
    "other": "Other Save"
}


def temporary_file_prefix(path):
    path = Path(path)
    project = Path(PROJECT_DIR)

    if path == project / "papers.json":
        category = "library"

    elif path.parent == project / "backups":
        category = "backup"

    elif path.parent == project / "drafts":
        category = "draft"

    elif path.parent == project / "recycle_bin":
        category = "recycle"

    elif path.suffix.lower() == ".md":
        category = "export"

    else:
        category = "other"

    return f".papers-{category}-"


def temporary_file_category(filename):
    for category, label in TEMPORARY_FILE_CATEGORIES.items():
        if filename.startswith(f".papers-{category}-"):
            return label

    return "Legacy or Unknown Save"


def inspect_interrupted_saves():
    project = Path(PROJECT_DIR)

    locations = [
        project,
        project / "backups",
        project / "drafts",
        project / "recycle_bin",
        project / "exports"
    ]

    report = {
        "files": [],
        "errors": [],
        "total_size": 0,
        "older_count": 0,
        "recent_count": 0
    }

    now = datetime.now().timestamp()

    for folder in locations:
        try:
            if not folder.exists():
                continue

            if (
                folder.is_symlink()
                or folder.is_junction()
                or not folder.is_dir()
            ):
                continue

            paths = list(folder.iterdir())

        except OSError as error:
            report["errors"].append(
                f"{folder.name}: {error}"
            )
            continue

        for path in paths:
            filename = path.name

            recognized = (
                (
                    filename.startswith(".papers-")
                    and filename.endswith(".tmp")
                )
                or filename == "papers.json.tmp"
            )

            if not recognized:
                continue

            try:
                if path.is_symlink() or not path.is_file():
                    continue

                info = path.stat()

                age_seconds = max(
                    0,
                    now - info.st_mtime
                )

                older = age_seconds >= 86400

                if older:
                    report["older_count"] += 1
                else:
                    report["recent_count"] += 1

                report["total_size"] += info.st_size

                report["files"].append({
                    "filename": filename,
                    "location": str(
                        path.relative_to(project)
                    ),
                    "category": temporary_file_category(
                        filename
                    ),
                    "size": info.st_size,
                    "modified": datetime.fromtimestamp(
                        info.st_mtime
                    ),
                    "older": older
                })

            except (OSError, ValueError, OverflowError) as error:
                report["errors"].append(
                    f"{filename}: {error}"
                )

    report["files"].sort(
        key=lambda item: item["modified"],
        reverse=True
    )

    return report


def format_interrupted_save_report(report):
    lines = [
        f"Temporary files: {len(report['files'])}",
        f"Less than 24 hours old: {report['recent_count']}",
        f"At least 24 hours old: {report['older_count']}",
        f"Total size: {report['total_size'] / 1024:.1f} KB",
        ""
    ]

    for item in report["files"]:
        modified = item["modified"].strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        lines.extend([
            item["category"],
            f"File: {item['location']}",
            f"Modified: {modified}",
            f"Size: {item['size'] / 1024:.1f} KB",
            ""
        ])

    if report["errors"]:
        lines.append("Inspection problems:")
        lines.extend(report["errors"])
        lines.append("")

    lines.extend([
        "These files may contain unfinished research.",
        "They may also belong to an active save operation.",
        "No temporary files have been changed or removed.",
        "Check your saved library and recovery drafts "
        "before attempting manual recovery."
    ])

    return "\n".join(lines)

def write_verified(path, data, before_publish=None):
    path = Path(path)
    temp = None

    try:
        with NamedTemporaryFile(
            dir=path.parent,
            prefix=temporary_file_prefix(path),
            suffix=".tmp",
            delete=False
        ) as file:
            temp = Path(file.name)

            file.write(data)
            file.flush()
            os.fsync(file.fileno())

        if temp.read_bytes() != data:
            raise OSError(
                "Temporary file verification failed."
            )

        if before_publish is None:
            if os.name == "nt":
                os.rename(temp, path)
                temp = None

            else:
                os.link(temp, path)

        else:
            before_publish()
            os.replace(temp, path)
            temp = None

    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)

            except OSError as error:
                warnings.warn(
                    f"Could not remove {temp.name}: {error}"
                )


BACKUP_TYPES = {
    "manual",
    "automatic",
    "scheduled",
    "protected"
}


def get_backup_metadata(filename):
    metadata = {
        "filename": filename,
        "type": "unknown",
        "created": None,
        "protected": True
    }

    match = re.fullmatch(
        r"papers-([0-9]{8}-[0-9]{6}-[0-9]{6})"
        r"(?:-(manual|automatic|scheduled|protected))?\.json",
        filename
    )

    if match is None:
        return metadata

    try:
        created = datetime.strptime(
            match.group(1),
            "%Y%m%d-%H%M%S-%f"
        )

    except ValueError:
        return metadata

    backup_type = match.group(2) or "legacy"

    metadata["type"] = backup_type
    metadata["created"] = created
    metadata["protected"] = backup_type not in {
        "automatic",
        "scheduled"
    }

    return metadata


def backup_library(
    *,
    backup_type="manual",
    allow_recovery=False
):
    if backup_type not in BACKUP_TYPES:
        raise ValueError("Unknown backup type.")

    source = Path(PROJECT_DIR) / "papers.json"
    data = source.read_bytes()

    folder = source.parent / "backups"
    folder.mkdir(exist_ok=True)

    stamp = datetime.now().strftime(
        "%Y%m%d-%H%M%S-%f"
    )

    try:
        prepare_library(json.loads(data))

    except ValueError as error:
        if not allow_recovery:
            raise ValueError(
                f"Cannot validate current library: {error}"
            ) from error

        write_verified(
            folder / f"recovery-{stamp}.json",
            data
        )

        return None

    destination = (
        folder / f"papers-{stamp}-{backup_type}.json"
    )

    write_verified(destination, data)

    return destination


def get_available_backups():
    backup_dir = Path(PROJECT_DIR) / "backups"

    if not backup_dir.is_dir():
        return []

    backups = []

    for path in backup_dir.iterdir():
        if (
            path.name.startswith("papers-")
            and path.name.endswith(".json")
            and path.is_file()
        ):
            backups.append(path.name)

    backups.sort(reverse=True)

    return backups

def get_retention_candidates(
    automatic_limit=30,
    scheduled_limit=20
):
    limits = {
        "automatic": automatic_limit,
        "scheduled": scheduled_limit
    }

    for limit in limits.values():
        if type(limit) is not int or limit < 1:
            raise ValueError(
                "Backup retention limits must be positive integers."
            )

    groups = {
        "automatic": [],
        "scheduled": []
    }

    folder = Path(PROJECT_DIR) / "backups"

    if not folder.exists():
        return []

    if folder.is_symlink() or folder.is_junction():
        raise ValueError(
            "Automatic cleanup cannot use a linked backup folder."
        )

    for filename in get_available_backups():
        metadata = get_backup_metadata(filename)

        if metadata["protected"]:
            continue

        backup_type = metadata["type"]

        if backup_type not in groups:
            continue

        path = folder / filename

        if path.is_symlink() or not path.is_file():
            continue

        try:
            load_backup(path)

        except (OSError, ValueError, RecursionError):
            continue

        groups[backup_type].append(metadata)

    candidates = []

    for backup_type, backups in groups.items():
        backups.sort(
            key=lambda item: item["created"],
            reverse=True
        )

        limit = limits[backup_type]

        candidates.extend(backups[limit:])

    return candidates


def create_scheduled_backup():
    source = Path(PROJECT_DIR) / "papers.json"
    folder = source.parent / "backups"

    if not source.exists():
        return None

    current_data = source.read_bytes()

    if not prepare_library(json.loads(current_data)):
        return None

    for filename in get_available_backups():
        metadata = get_backup_metadata(filename)

        if metadata["type"] != "scheduled":
            continue

        path = folder / filename

        if path.is_symlink():
            continue

        previous_data = path.read_bytes()

        if previous_data == current_data:
            return None

        break

    destination = backup_library(
        backup_type="scheduled"
    )

    if destination is None:
        raise OSError(
            "The scheduled backup was not created."
        )

    if (
        destination.read_bytes() != current_data
        or source.read_bytes() != current_data
    ):
        raise OSError(
            "The library changed during scheduled backup "
            "or backup verification failed."
        )

    return destination


def run_backup_maintenance(
    *,
    cleanup_enabled=False,
    automatic_limit=30,
    scheduled_limit=20
):
    result = {
        "created": None,
        "removed": [],
        "errors": []
    }

    created = create_scheduled_backup()

    if created is None:
        return result

    result["created"] = created.name

    if cleanup_enabled is not True:
        return result

    folder = Path(PROJECT_DIR) / "backups"
    source = Path(PROJECT_DIR) / "papers.json"

    try:
        candidates = get_retention_candidates(
            automatic_limit,
            scheduled_limit
        )

        verified_data = created.read_bytes()

        if (
            created.is_symlink()
            or verified_data != source.read_bytes()
        ):
            raise OSError(
                "Backup verification failed before cleanup."
            )

        for candidate in candidates:
            filename = candidate["filename"]
            path = folder / filename

            if path == created:
                continue

            metadata = get_backup_metadata(filename)

            if (
                metadata["protected"]
                or metadata["type"] not in {
                    "automatic",
                    "scheduled"
                }
            ):
                continue

            try:
                if (
                    folder.is_symlink()
                    or folder.is_junction()
                    or path.is_symlink()
                    or not path.is_file()
                ):
                    continue

                if (
                    created.read_bytes() != verified_data
                    or source.read_bytes() != verified_data
                ):
                    result["errors"].append(
                        "The library or scheduled backup changed. "
                        "Cleanup stopped."
                    )
                    break

                load_backup(path)

                path.unlink()

                result["removed"].append(filename)

            except (OSError, ValueError, RecursionError) as error:
                result["errors"].append(
                    f"{filename}: {error}"
                )

    except (OSError, ValueError, RecursionError) as error:
        result["errors"].append(str(error))

    return result

def choose_backup():
    backups = get_available_backups()

    if not backups:
        print("No backups available.")
        return None

    print("Available Backups:")

    for index, filename in enumerate(backups, start=1):
        print(f"{index}. {filename}")

    choice = input("Select a backup, or press Enter to cancel: ").strip()

    if not choice:
        return None

    try:
        index = int(choice) - 1
    except ValueError:
        print("Please enter a valid number.")
        return None

    if 0 <= index < len(backups):
        return backups[index]

    print("Invalid backup number.")
    return None

def check_text_fields(record, fields, location):
    for field in fields:
        if field in record and not isinstance(record[field], str):
            raise ValueError(f"{location}: {field} must be text.")

def validate_paper_ids(papers):
    seen = {}

    for number, paper in enumerate(papers, start=1):
        if "paper_id" not in paper:
            continue

        value = paper["paper_id"]

        try:
            identifier = UUID(value) if isinstance(value, str) else None

        except ValueError:
            identifier = None

        if (
            identifier is None
            or identifier.version != 4
            or str(identifier) != value
        ):
            raise ValueError(
                f"Paper {number}: invalid paper_id. "
                "Expected a lowercase UUID4."
            )

        if value in seen:
            raise ValueError(
                f"Papers {seen[value]} and {number} "
                "share the same paper_id."
            )

        seen[value] = number


def assign_missing_ids(papers):
    validate_paper_ids(papers)

    for paper in papers:
        if "paper_id" not in paper:
            paper["paper_id"] = str(uuid4())

    validate_paper_ids(papers)


def migrate_paper_ids(papers):
    count = sum(
        "paper_id" not in paper
        for paper in papers
    )

    if not count:
        print("No missing paper IDs.")
        return

    if not confirm_action(
        f"Back up the library and assign IDs to {count} papers? (yes/no): "
    ):
        print("Migration canceled.")
        return

    assign_missing_ids(papers)

    return f"Assigned {count} permanent paper IDs."

def prepare_library(papers):
    if not isinstance(papers, list):
        raise ValueError("The library must be a list of papers.")

    text_fields = [
        "notes", "pdf_path", "extracted_text",
        "date_added", "doi", "source_url"
    ]

    text_fields.extend(
        key for key, _ in DISCOVERY_FIELDS + RESEARCH_FIELDS
    )

    journal_fields = [
        key for key, _ in READING_QUESTIONS
    ]

    prepared = deepcopy(papers)

    for number, paper in enumerate(prepared, start=1):
        location = f"Paper {number}"

        if not isinstance(paper, dict):
            raise ValueError(f"{location} must be a dictionary.")

        for field in ("title", "author"):
            if not isinstance(paper.get(field), str):
                raise ValueError(f"{location}: {field} must be text.")

        year = paper.get("publication_year")

        if (
            isinstance(year, str)
            and year.isascii()
            and year.isdigit()
            and len(year) == 4
        ):
            year = int(year)
            paper["publication_year"] = year

        if type(year) is not int or not 1 <= year <= 9999:
            raise ValueError(f"{location}: invalid publication_year.")

        status = paper.get("status")

        if isinstance(status, str):
            status = status.strip().lower()

            if status == "completed":
                status = "read"

        if status not in ("to read", "reading", "read"):
            raise ValueError(f"{location}: missing or unknown status.")

        paper["status"] = status

        check_text_fields(paper, text_fields, location)

        if "tag" in paper:
            old = paper.pop("tag")

            if isinstance(old, str):
                old = [old] if old else []

            if not isinstance(old, list) or not all(
                isinstance(t, str) for t in old
            ):
                raise ValueError(f"{location}: invalid legacy tag.")

            if "tags" in paper and old and old != paper["tags"]:
                raise ValueError(f"{location}: tag and tags disagree.")

            paper.setdefault("tags", old)

        tags = paper.get("tags", [])

        if not isinstance(tags, list) or not all(
            isinstance(t, str) for t in tags
        ):
            raise ValueError(
                f"{location}: tags must be a list of text values."
            )

        journal = paper.get("reading_journal", [])

        if not isinstance(journal, list):
            raise ValueError(
                f"{location}: reading_journal must be a list."
            )

        for index, entry in enumerate(journal, start=1):
            entry_name = f"{location}, journal entry {index}"

            if not isinstance(entry, dict):
                raise ValueError(
                    f"{entry_name} must be a dictionary."
                )

            if not isinstance(entry.get("timestamp"), str):
                raise ValueError(
                    f"{entry_name}: timestamp must be text."
                )

            check_text_fields(
                entry,
                journal_fields,
                entry_name
            )
    validate_paper_ids(prepared)

    return prepared

def load_backup(path):
    with open(path, "rb") as file:
        return prepare_library(json.load(file))

def restore_backup(papers):
    filename = choose_backup()

    if filename is None:
        return

    backup_path = os.path.join(PROJECT_DIR, "backups", filename)

    try:
        restored_papers = load_backup(backup_path)
    except (OSError, ValueError) as error:
        print(f"Cannot restore backup: {error}")
        return

    print(f"Selected backup: {filename}")
    print(f"Papers in backup: {len(restored_papers)}")

    if not confirm_action("Replace your current library with this backup? (yes/no): "):
        print("Restoration canceled.")
        return

    assign_missing_ids(restored_papers)
    papers[:] = restored_papers
    return "Library restored successfully!"

def save_papers(papers, *, backup_type="automatic"):
    path = Path(PROJECT_DIR) / "papers.json"
    prepared = prepare_library(papers)

    try:
        data = json.dumps(
            prepared,
            indent=4,
            allow_nan=False
        ).encode("utf-8")

    except TypeError as error:
        raise ValueError(
            f"Cannot serialize library: {error}"
        ) from error

    if json.loads(data) != prepared:
        raise ValueError(
            "The library cannot be saved without changing data."
        )

    def protect_previous():
        try:
            backup_library(
                backup_type=backup_type,
                allow_recovery=True
            )

        except OSError as error:
            raise OSError(
                f"Previous library could not be protected: {error}"
            ) from error

    try:
        path.stat()

    except FileNotFoundError:
        write_verified(path, data)

    else:
        write_verified(path, data, protect_previous)

def load_papers():
    path = Path(PROJECT_DIR) / "papers.json"

    try:
        data = path.read_bytes()

    except FileNotFoundError:
        return []

    try:
        return prepare_library(json.loads(data))

    except RecursionError as error:
        raise ValueError(
            "Library data is nested too deeply."
        ) from error

def find_search_matches(paper, search_text):
    matches = []

    search_fields = {
        "Title": paper.get("title", ""),
        "Author": paper.get("author", ""),
        "Tags": ", ".join(get_paper_tags(paper)),
        "Personal Notes": paper.get("notes", ""),
        "PDF Text": paper.get("extracted_text", ""),
        "DOI": paper.get("doi", ""),
        "Source URL": paper.get("source_url", "")
    }

    search_text = search_text.strip().lower()

    if not search_text:
        return []

    for label, value in search_fields.items():
        if search_text in value.lower():
            matches.append(label)

    for field_key, field_label in DISCOVERY_FIELDS + RESEARCH_FIELDS:
        answer = paper.get(field_key, "")

        if search_text in answer.lower():
            matches.append(field_label)

    journal = paper.get("reading_journal", [])

    for number, entry in enumerate(journal, start=1):
        for field_key, question_text in READING_QUESTIONS:
            answer = entry.get(field_key, "")

            if search_text in answer.lower():
                label = field_key.replace("_", " ").title()
                matches.append(f"Journal Entry {number}: {label}")            

    return matches           

def search_papers(papers):
    search_text = input("Search papers: ").strip()

    if not search_text:
        print("Search canceled.")
        return

    found_papers = []

    for paper in papers:
        matches = find_search_matches(paper, search_text)

        if matches:
            found_papers.append((paper, matches))

    if not found_papers:
        print("No papers found matching your search.")
        return

    print(f"\nFound {len(found_papers)} matching papers:\n")

    for number, (paper, matches) in enumerate(found_papers, start=1):
        print(f"{number}. {paper['title']} ({paper['publication_year']})")
        print(f"   Author: {paper['author']}")
        print(f"   Matched in: {', '.join(matches)}")
        print()

    while True:
        choice_text = input(
            "Enter a paper number to view details, or press Enter to cancel: "
        ).strip()

        if not choice_text:
            return

        try:
            index = int(choice_text) - 1
        except ValueError:
            print("Please enter a valid number.")
            continue

        if 0 <= index < len(found_papers):
            paper, matches = found_papers[index]
            display_paper(paper)
            return

        print("That paper number does not exist.")

def delete_paper(papers):
    import recycle_bin

    paper = choose_paper(
        papers,
        "move to the Recycle Bin"
    )

    if paper is None:
        return

    if not paper.get("paper_id"):
        print(
            "This paper needs a permanent ID. "
            "Use option M before moving it."
        )
        return

    print(f"\nSelected paper: {paper['title']}")
    print("Your research will be preserved in the Recycle Bin.")
    print("The original PDF and recovery drafts will remain.")
    print("A protected library backup will be created.")

    if not confirm_action(
        "Move this paper to the Recycle Bin? (yes/no): "
    ):
        print("Move canceled.")
        return

    try:
        record = recycle_bin.create_record(paper)

    except (ValueError, TypeError, RecursionError) as error:
        print(f"Cannot prepare recovery record: {error}")
        return

    while True:
        try:
            recycle_bin.move_to_recycle_bin(
                papers,
                record
            )

        except (
            OSError, ValueError, TypeError, RecursionError
        ) as error:
            print(f"Move failed: {error}")

            while True:
                choice = input(
                    "Type retry or cancel: "
                ).strip().lower()

                if choice == "cancel":
                    print(
                        "Move canceled. Any existing recovery "
                        "record has been preserved."
                    )
                    return

                if choice == "retry":
                    break

        else:
            print("Paper moved to the Recycle Bin.")
            return

def edit_paper(papers):
    paper = choose_paper(papers, "edit")

    if paper is None:
        return

    print(f"Editing: {paper['title']}")
    print("What would you like to edit? ")
    editable_fields = {
        "1": ("title", "Title"),
        "2": ("author", "Author"),
        "3": ("publication_year", "Publication Year"),
        "4": ("tags", "Tags"),
        "5": ("status", "Status"),
        "6": ("notes", "Notes"),
        "7": ("pdf_path", "PDF Path"),
        "8": ("doi", "DOI"),
        "9": ("source_url", "Source URL")
    }

    next_choice_number = len(editable_fields) + 1

    for field_key, field_label in DISCOVERY_FIELDS + RESEARCH_FIELDS:
        editable_fields[str(next_choice_number)] = (field_key, field_label)
        next_choice_number = next_choice_number + 1

    for choice_number, field_info in editable_fields.items():
        field_key, field_label = field_info
        print(f"{choice_number}. {field_label}")

    field_choice = input("Choose a field: ").strip()

    if field_choice in editable_fields:
        field_key, field_label = editable_fields[field_choice]

        if field_key == "publication_year":
            new_value = get_publication_year()
        elif field_key == "tags":
            new_value = get_tags()
        elif field_key == "status":
            new_value = get_status()
        elif field_key == "pdf_path":
            new_value = clean_pdf_path(input("Enter new PDF path: "))
        elif field_key == "doi":
            new_value = normalize_doi(input("Enter new DOI: "))    
        else:
            new_value = input(f"Enter new {field_label}: ").strip()
        if field_key == "pdf_path" and new_value != paper.get("pdf_path", ""):
            paper.pop("extracted_text", None)


        paper[field_key] = new_value
    else:
        print("Invalid choice. No changes made.")
        return

    return "Paper updated successfully!"
            
def show_menu():
    print("Research Library Menu")
    print("1. Add paper")
    print("2. View library")
    print("3. Search papers")
    print("4. Move paper to Recycle Bin")
    print("5. Edit paper")
    print("6. Filter by status")
    print("7. Filter by tag")
    print("8. List all tags")
    print("9. Reading dashboard")
    print("10. Filter by year")
    print("11. Review paper")
    print("12. List missing PDFs")
    print("13. Open PDF")
    print("14. Preview PDF text")
    print("15. Restore backup")
    print("16. Export for ChatGPT")
    print("17. Exit")
    print("M. Assign missing paper IDs")
    print("R. Restore recycled paper")

def pause_before_menu():
    input("Press Enter to return to the menu...")         

def filter_by_status(papers):
    if len(papers) == 0:
        print("Your library is empty.")
        return
    
    status = get_status()

    matching_papers = []

    for paper in papers:
        if paper['status'] == status:
            matching_papers.append(paper)

    if len(matching_papers) == 0:
        print("No papers found with that status.")
    else:
        display_paper_list(matching_papers)

def filter_by_tag(papers):
    if len(papers) == 0:
        print("Your library is empty.")
        return
    
    tag_search = input("Enter tag to filter by: ").strip().lower()

    matching_papers = []

    for paper in papers:
        tags = get_paper_tags(paper)

        for tag in tags:
            if tag_search == tag.lower():
                matching_papers.append(paper)
        
    if len(matching_papers) == 0:
        print("No papers found with that tag.")
    else:
        display_paper_list(matching_papers)

def filter_by_year(papers):
    if len(papers) == 0:
        print("Your library is empty.")
        return
    year = get_publication_year()

    matching_papers = []

    for paper in papers:
        if paper['publication_year'] == year:
            matching_papers.append(paper)

    if len(matching_papers) == 0:
        print("No papers found from that year.")
    else:
        display_paper_list(matching_papers)

def list_all_tags(papers):
    all_tags = set()

    for paper in papers:
        tags = get_paper_tags(paper)

        for tag in tags:
            if tag !="":
                all_tags.add(tag)

    if len(all_tags) == 0:
        print("No tags found.")
    else:
        print("Tags in your library:")
        for tag in sorted(all_tags):
            print(f"- {tag}")

def get_latest_journal_entry(paper):
    journal = paper.get("reading_journal", [])

    if not journal:
        return None

    return journal[-1]

def get_currently_reading(papers):
    currently_reading = []

    for paper in papers:
        if paper.get("status") == "reading":
            latest_entry = get_latest_journal_entry(paper)

            currently_reading.append((paper, latest_entry))

    return currently_reading

def get_recently_added(papers, limit=5):
    dated_papers = []

    for paper in reversed(papers):
        if paper.get("date_added"):
            dated_papers.append(paper)

    sorted_papers = sorted(
        dated_papers,
        key=lambda paper: paper["date_added"],
        reverse=True
    )

    return sorted_papers[:limit]

def get_library_stats(papers):
    stats = {
        "total": len(papers),
        "to read": 0,
        "reading": 0,
        "read": 0
    }

    for paper in papers:
        status = paper["status"]

        if status in ("to read", "reading", "read"):
            stats[status] += 1

    return stats

def show_library_stats(papers):
    stats = get_library_stats(papers)

    print("Library Statistics:")
    print(f"Total papers: {stats['total']}")
    print(f"To read: {stats['to read']}")
    print(f"Reading: {stats['reading']}")
    print(f"Read: {stats['read']}")

def show_reading_dashboard(papers):
    print("=" * 50)
    print("RESEARCH DASHBOARD".center(50))
    print("=" * 50)
    print()

    show_library_stats(papers)

    currently_reading = get_currently_reading(papers)
    recently_added = get_recently_added(papers)
    dashboard_papers = []

    print()
    print("-" * 50)
    print("CURRENTLY READING")
    print("-" * 50)

    if not currently_reading:
        print("No papers currently being read.")

    for paper, entry in currently_reading:
        dashboard_papers.append(paper)
        number = len(dashboard_papers)
        print()
        print(f"{number}. {paper['title']}")
        print(f"   Author: {paper['author']}")

        if entry is not None:
            timestamp = entry.get("timestamp", "Unknown")
            progress = entry.get("reading_progress") or "Not recorded"
            next_steps = entry.get("next_steps") or "Not recorded"

            print(f"   Last Session: {timestamp[:10]}")
            print(f"   Progress: {progress}")
            print(f"   Next Steps: {next_steps}")
        else:
            print("   Last Session: No journal entries")

    print()
    print("-" * 50)
    print("RECENTLY ADDED")
    print("-" * 50)

    if not recently_added:
        print("No recently added papers.")

    for paper in recently_added:
        dashboard_papers.append(paper)
        number = len(dashboard_papers)
        print()
        print(f"{number}. {paper['title']}")
        print(f"   Added: {paper['date_added']}")

    print()
    print("=" * 50)

    if not dashboard_papers:
        return

    while True:
        choice_text = input(
            "Enter a paper number to view details, or press Enter to return to the menu: "
        ).strip()

        if not choice_text:
            return

        try:
            index = int(choice_text) - 1
        except ValueError:
            print("Please enter a valid number.")
            continue

        if 0 <= index < len(dashboard_papers):
            display_paper(dashboard_papers[index])
            return

        print("That paper number does not exist.")

def ask_review_question(paper, field_key, question_text):
    current_answer = paper.get(field_key, "")

    if current_answer != "":
        print(f"Current answer: {current_answer}")

    answer = input(question_text).strip()

    if answer != "":
        paper[field_key] = answer

def extract_pdf_text(pdf_path):
    full_path = os.path.join(PROJECT_DIR, pdf_path)
    reader = PdfReader(full_path)

    extracted_text = ""

    for page in reader.pages:
        extracted_text += (page.extract_text() or "") + "\n"

    return extracted_text.strip() 

def preview_pdf_text(papers):
    paper = choose_paper(papers, "preview text from")

    if paper is None:
        return

    pdf_path = paper.get("pdf_path", "")

    if not pdf_file_exists(pdf_path):
        print("PDF file not found.")
        return

    try:
        text = extract_pdf_text(pdf_path)

        if not text:
            print("No extractable text found.")
            return

        print(f"Text Preview: {paper['title']}")
        print(text[:1000])

        if confirm_action("Would you like to save the extracted text? (yes/no): "):
            paper["extracted_text"] = text
            return "Extracted text saved successfully!"
        else:
            print("Extracted text was not saved.")

    except Exception as error:
        print(f"Unable to extract PDF text: {error}")       

def open_pdf(papers):
    paper = choose_paper(papers, "open a PDF for")

    if paper is None:
        return

    pdf_path = paper.get("pdf_path", "")

    if not pdf_path:
        print("No PDF is attached to this paper.")
        return

    if not pdf_path.lower().endswith(".pdf"):
        print("The selected file must be a PDF.")
        return

    if not pdf_file_exists(pdf_path):
        print("PDF file not found.")
        return

    full_path = os.path.join(PROJECT_DIR, pdf_path)

    try:
        os.startfile(full_path)
        print("Opening PDF...")
    except OSError as error:
        print(f"Unable to open PDF: {error}")        

def list_missing_pdfs(papers):
    if len(papers) == 0:
        print("Your library is empty.")
        return

    missing_pdfs = []

    for paper in papers:
        pdf_path = paper.get("pdf_path", "")

        if not pdf_file_exists(pdf_path):
            missing_pdfs.append(paper)

    if len(missing_pdfs) == 0:
        print("All papers have valid PDF paths.")
    else:
        print("Papers with missing PDF files:")
        display_paper_list(missing_pdfs)

def add_reading_entry(paper):
    print("Active Reading Journal")
    print("Press Enter to skip any question.")

    entry = {}

    for field_key, question_text in READING_QUESTIONS:
        answer = input(question_text).strip()

        if answer != "":
            entry[field_key] = answer

    if not entry:
        print("No entry added.")
        return False

    entry["timestamp"] = datetime.now().isoformat(timespec="seconds")

    if "reading_journal" not in paper:
        paper["reading_journal"] = []

    paper["reading_journal"].append(entry)
    return True

def review_paper(papers):
    paper = choose_paper(papers, "review")
    if paper is None:
        return
        
    print(f"Reviewing: {paper['title']}")

    if paper["status"] == "to read":
        questions = DISCOVERY_QUESTIONS
        print("Paper Discovery")

    elif paper["status"] == "reading":
        if add_reading_entry(paper):
            return "Reading journal entry saved."
        return

    else:
        questions = REVIEW_QUESTIONS
        print("Research Review")

    print("Press Enter to keep the current answer.")
    total_questions = len(questions)

    for question_number, (field_key, question_text) in enumerate(questions, start=1):
        print(f"Question {question_number} of {total_questions}:")
        ask_review_question(paper, field_key, question_text)
    return "Review complete. Answers saved."


def add_paper(papers):
    paper = create_paper()

    if paper is None:
        return

    if not confirm_duplicate_paper(papers, paper):
        print("Paper addition canceled.")
        return

    assign_missing_ids([paper])
    papers.append(paper)

    return "Paper added successfully!"

def restore_recycled_paper(papers):
    import recycle_bin

    try:
        records, problems = recycle_bin.list_records()

    except (OSError, ValueError) as error:
        print(f"Cannot open the Recycle Bin: {error}")
        return

    if problems:
        print(
            f"Warning: {len(problems)} unreadable "
            "record(s) have been preserved."
        )

    if not records:
        print("No readable papers in the Recycle Bin.")
        return

    print("\nRecycle Bin")

    for number, record in enumerate(records, start=1):
        paper = record["paper"]

        deleted_at = datetime.fromisoformat(
            record["deleted_at"]
        ).astimezone()

        print(
            f"\n{number}. {paper['title']}"
            f"\n   Author: {paper['author']}"
            f"\n   Deleted: "
            f"{deleted_at.strftime('%Y-%m-%d %H:%M')}"
        )

    choice = input(
        "\nSelect a paper or press Enter to cancel: "
    ).strip()

    if not choice:
        return

    try:
        index = int(choice) - 1

    except ValueError:
        print("Please enter a valid paper number.")
        return

    if not 0 <= index < len(records):
        print("That paper number does not exist.")
        return

    record = records[index]
    paper = record["paper"]

    try:
        details = recycle_bin.get_restore_details(
            papers,
            record
        )

    except (
        OSError, ValueError, TypeError, RecursionError
    ) as error:
        print(f"Cannot inspect this record: {error}")
        return

    print(f"\nTitle: {paper['title']}")
    print(f"Author: {paper['author']}")
    print(f"Publication Year: {paper['publication_year']}")
    print(f"Reading Status: {paper['status']}")
    print(f"PDF: {details['pdf_status']}")

    if details["pdf_status"] in ("Missing", "Unavailable"):
        print(
            "\nWarning: The original PDF is unavailable. "
            "Its saved path will be preserved."
        )

    if details["existing"] is not None:
        print(
            "\nConflict detected: This paper's permanent "
            "ID is already in the active library."
        )

        differences = details["differences"]

        if differences:
            print("\nResearch comparison:")

            for key, values in differences.items():
                label = key.replace("_", " ").title()

                active = str(values["active"])
                recycled = str(values["recycled"])

                print(f"\n{label}")
                print(f"  Active: {active[:300]}")
                print(f"  Recycled: {recycled[:300]}")

                if len(active) > 300 or len(recycled) > 300:
                    print("  (Preview shortened.)")

        else:
            print("Both records contain identical research.")

        print("\nOnly restoration as a separate copy is available.")

    if details["duplicate"] is not None:
        duplicate = details["duplicate"]

        print("\nPossible duplicate detected:")

        if details["match_type"] == "doi":
            print("Match: DOI")
        else:
            print("Match: Title and publication year")

        print(f"Existing title: {duplicate['title']}")
        print(f"Author: {duplicate['author']}")

    print("\nRestoration Options")

    if details["can_restore_original"]:
        print("1. Restore original paper")

    print("2. Restore as a separate copy")
    print("Press Enter to cancel.")

    action = input("Choose an option: ").strip()

    if not action:
        return

    if action == "1" and details["can_restore_original"]:
        as_copy = False

    elif action == "2":
        as_copy = True

    else:
        print("Invalid restoration option.")
        return

    if as_copy:
        print(
            "\nA new permanent paper ID will be created. "
            "Existing recovery drafts will remain associated "
            "with the original ID."
        )

    else:
        print(
            "\nThe original permanent paper ID will be restored."
        )

    print("A protected backup will be created if a library exists.")
    print("The recycle bin record will be removed after saving.")

    if not confirm_action(
        "Proceed with restoration? (yes/no): "
    ):
        print("Restoration canceled.")
        return

    try:
        result = recycle_bin.restore_record(
            papers,
            record,
            as_copy=as_copy,
            allow_duplicate=details["duplicate"] is not None
        )

    except (
        OSError, ValueError, TypeError, RecursionError
    ) as error:
        print(f"Restoration failed: {error}")
        return

    print("\nPaper restored successfully.")

    if result["warning"]:
        print(result["warning"])

def apply_cli_change(papers, action):
    if action is delete_paper:
        delete_paper(papers)
        return

    draft = deepcopy(papers)

    try:
        message = action(draft)

    except (OSError, ValueError) as error:
        print(f"Cannot complete action: {error}")
        return

    if not message:
        return

    while True:
        try:
            if prepare_library(load_papers()) != papers:
                raise ValueError(
                    "Library changed on disk. Restart before editing."
                )

            backup_type = (
                "protected"
                if action in (delete_paper, restore_backup)
                else "automatic"
            )

            save_papers(
                draft,
                backup_type=backup_type
            )

        except (OSError, ValueError) as error:
            print(f"Not saved: {error}")

            while True:
                choice = input(
                    "Type retry or discard: "
                ).strip().lower()

                if choice == "discard":
                    print("Changes discarded.")
                    return

                if choice == "retry":
                    break

        else:
            papers[:] = draft
            print(message)
            return


if __name__ == "__main__":
    report = inspect_interrupted_saves()

    if report["files"] or report["errors"]:
        print("\nInterrupted Save Inspection")
        print(format_interrupted_save_report(report))
        print()

    try:
        papers = prepare_library(load_papers())

    except (OSError, ValueError) as error:
        raise SystemExit(f"Cannot open library: {error}")

    changes = {
        "1": add_paper,
        "4": delete_paper,
        "5": edit_paper,
        "11": review_paper,
        "14": preview_pdf_text,
        "15": restore_backup,
        "m": migrate_paper_ids,
    }

    views = {
        "2": display_library,
        "3": search_papers,
        "6": filter_by_status,
        "7": filter_by_tag,
        "8": list_all_tags,
        "9": show_reading_dashboard,
        "10": filter_by_year,
        "12": list_missing_pdfs,
        "13": open_pdf,
        "16": export_for_chatgpt,
    }

    while True:
        show_menu()
        choice = input("Enter your choice: ").strip().lower()

        if choice == "17":
            print("Goodbye!")
            break

        elif choice == "r":
            restore_recycled_paper(papers)

        elif choice in changes:
            apply_cli_change(papers, changes[choice])

        elif choice in views:
            views[choice](papers)

        else:
            print("Invalid choice. Please try again.")

        pause_before_menu()