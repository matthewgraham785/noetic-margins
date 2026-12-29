# Noetic Margins

![Noetic Margins: A personal research notebook for academic reading](docs/images/banner.png)

Created and developed by **Matthew Graham** under the **MG Design** brand.
For feedback and licensing inquiries, contact [hello@mgdesignexcellence.com](mailto:hello@mgdesignexcellence.com).

A local-first academic research workspace built with Python and PySide6.
I built it to keep the questions I ask before reading a paper alongside the
notes I take while reading and the conclusions I reach afterward.

[Download Windows x64 Preview 2](https://github.com/matthewgraham785/noetic-margins/releases/tag/v2.0.0-preview.2) · [Academic portfolio](PORTFOLIO.md) · [Screenshot gallery](GALLERY.md) · [Run from source](#how-to-run) · [Full guide](GUIDE.md)

Choose the Setup executable ending in `x64-r1.exe` under Assets.
This unsigned preview runs on Windows
10 or 11 x64 without Python. See the release notes for prerequisites, checksums
and backup instructions.

![A fictional paper open beside personal notes about how to interpret trust](docs/images/reading.png)

## Why I built it

When I add a paper to my reading list, I know why it caught my attention.
I don't know its main finding yet. That distinction changed how I designed
the notebook: I can record my initial questions, take notes while reading,
and come back to my first impressions when I write my review.

As I prepare for graduate study in Human-Centered AI, I'm practicing how
to identify a research problem, explain a finding in my own words and
recognize what I still need to ask. Building the notebook gave me a
practical way to teach myself Python with AI guidance.

My design principle is **think first, let AI assist second**. The app
doesn't call an AI service. I can choose which papers to export, inspect
the Markdown file and decide whether to share it.

In [How I built Noetic Margins](PORTFOLIO.md), I explain why I separated
the reading journal from the final review and how debugging with Codex
helped me understand the difference between a list and a dictionary.

## From reading list to final review

1. **To Read:** Save a citation and record what drew you to it in Discovery.
2. **Reading:** Keep the PDF open while you add notes and dated journal entries.
3. **Completed:** Write a takeaway in Final Review, then compare it with the questions you started with.

![Research dashboard with papers in progress, recent additions and reading counts](docs/images/dashboard.png)

The dashboard brings me back to my last journal entry. In My Library, I can
filter by status, tag and year, search across saved PDF text and my notes,
and change a paper's reading status without opening an edit form.

![My Library with status dropdowns and the selected paper's notebook preview](docs/images/library.png)

[View all six workspace examples](GALLERY.md). All screenshots use fictional material.

## How I'm Learning Python

I started this project as a Python beginner because I wanted to learn by building a tool I'd actually use. I decide what I want the app to do, write the Python in VS Code, and try each feature myself.

I use OpenAI Codex as a guide. It explains Python concepts, provides code that I paste into VS Code, reviews my changes, helps me debug, and runs tests. I also ask Codex to draft and update this README and my private development log.

I review changes and usually commit them myself. For the public release, I asked Codex to make and push some commits on my behalf and publish the Windows preview on GitHub.

My goal is to be able to explain how the code works, why I made each decision, and what I learned when something went wrong.

I also delegated specific implementation tasks to Codex, including automated tests and packaging. [Development credits](INTELLECTUAL_PROPERTY.md)

## Features and tools

- **Desktop and command line:** Python, PySide6 and shared library logic.
- **PDFs:** Qt PDF for reading and pypdf for searchable text extraction.
- **Research protection:** Local JSON storage, backups, recovery drafts and a recycle bin.
- **Optional sharing:** Export selected papers and notes as Markdown without attaching PDF files or extracted text.

## How to run

The Windows installer does not require Python. To run **from source** instead,
install Python 3.14 and run these commands in PowerShell from the project root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-gui.txt
.\.venv\Scripts\python.exe main.py
```

For the command line, use `.\.venv\Scripts\python.exe paper_library.py` after setup.
Both start with the same empty local library on a fresh checkout.

[User and technical guide](GUIDE.md) · [Keyboard shortcuts](GUIDE.md#keyboard-shortcuts) · [Tests](GUIDE.md#run-the-recovery-tests) · [Design decisions](DESIGN.md)

## Licensing status

The [personal and academic use license](LICENSE.md) covers the original
software and documentation, including Windows Preview 2. It is source-available,
not open source. See [authorship and branding](INTELLECTUAL_PROPERTY.md) and
[third-party notices](THIRD_PARTY_NOTICES.md).
See the [font, icon and library acknowledgments](assets/licenses/).
