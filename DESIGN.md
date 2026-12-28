# Noetic Margins

**Where reading becomes thinking.**

Design reference for the Version 1.8 Windows desktop preview. The [README](README.md)
describes what works today. The decisions below guide development; approval
does not mean every feature ships in 1.8.

## Purpose

Help researchers distinguish what a paper says from what they think about it.
Keep the source, personal observations, and developing questions easy to revisit.
Start with an empty local workspace. No accounts, hosting, shared database, or AI
API are required. Export for ChatGPT creates a local Markdown file for the user
to review and share manually. Nothing is uploaded automatically.

## Version 1.8 delivery order

The core workflows for A through F are working. G is underway, with the core features of G1 through G4 implemented.

- **A. Paper management:** Share the Add/Edit form, check duplicates, support
  status and attachment changes, protect drafts, and confirm deletion.
- **B. Notes:** Add a dedicated editor, autosave, and visible save states.
- **C. Reading workspace:** Read the PDF beside Notes, with zoom, page
  navigation, a saved divider position, and bookmarks by PDF path.
- **D. Library navigation:** Search, sort, and filter. Display rows map to
  library indexes. Permanent IDs identify records independently of display order.
- **E. Dashboard:** Add sidebar navigation, reading progress, and recent papers.
- **F. Export and recovery:** Export Markdown, manage and preview backups,
  and validate them before restoration. Crash recovery is still planned.
- **G. Design and testing:** Apply the visual identity and accessibility
  preferences. Test real reading and writing sessions before packaging.

Version 2.0 targets a packaged Windows application with double-click launch.
PDF annotations, page-linked notes, and note revision history can follow the
core reading workflow.

Keep calculations and data access separate from prompts, printing, and Qt
widgets. Reuse the existing JSON records and helpers. Avoid a second copy of
the library or a second implementation of matching and validation rules.

## Milestone G roadmap

**P7.4 approved:** The owner reviewed the README and screenshots. Lead with the reading workspace, author
credit and personal motivation. Use the dashboard and library to show the
rest of the workflow. Link the [gallery](GALLERY.md) and [guide](GUIDE.md).
Plan a source and portfolio release first, with binaries deferred.
Keep the distribution hold in effect until review and explicit approval.

**P7.2 approved:** The [academic portfolio](PORTFOLIO.md) credits Matthew
Graham as creator and developer and MG Design as the brand. Use examples
from building and testing the notebook to show self-directed Python learning
and research habits. Keep AI-assisted development distinct from optional
Markdown sharing.

**Redistribution verification:** Package only allowlisted,
checksum-verified upstream archives for review. Keep them separate from
the installer and publish neither until release review is complete.
Require the Microsoft x64
runtime separately rather than shipping app-local Microsoft runtime DLLs.
Use the Windows UCRT. The owner reported a successful laptop test without
the bundled software OpenGL fallback. Verify the missing-runtime prompt
separately on a clean Windows system. Include the Qt
source manifest and embedded dependency notices with the candidate.
Build with the tracked Windows spec,
not raw PyInstaller defaults. Omit the unused Qt Virtual Keyboard plugin
and its dependency chain. Remove only named obsolete DLLs during upgrades.
The owner tested the updated build and reported no issues with the research
workflow. Keep the exclusions in future builds. Retest Windows touch and
assistive input separately before release.

Proposed terms allow personal use,
teaching, funded academic research and private modifications. Commercial use
and redistribution require written permission, subject to independent rights.
Credit Matthew Graham as creator and MG Design as the brand. Review the
drafts and bundled dependencies before any public release.

Keep the development repository private. Prepare a history-free public
snapshot and document the unsigned installer, its SHA-256 checksum and
known limitations before distribution. Publisher verification is separate
from the MG Design brand.

Quick status changes save immediately in My Library and Paper Details.
After sorting, keyboard focus follows the paper. If filtering hides it,
focus returns to the status filter.

Install for the current user with a Start menu shortcut and optional desktop
shortcut. Keep the Inno Setup AppId stable across upgrades. The installer
must not own or remove the research directory.

The Windows executable and Qt windows use the same ten-size ICO. A navy
background keeps the white N visible on light surfaces. Keep the original
SVG for the sidebar and About artwork. Match the About label to the Windows
product version, keeping preview builds explicitly marked as prereleases.

Keep bundled fonts and icons with the program. Packaged research data lives
under the Windows user's local application data folder so replacing the
program does not replace research. Source runs keep the project library.
No automatic migration of development data is planned.
The 17 decisions below set direction. G7 is the release check, not a reason
to delay packaging for every optional enhancement.

| Stage | Work in order | How to check it |
| --- | --- | --- |
| G1 | **Complete.** Shared themes cover the desktop workflows. The sidebar selector saves the appearance in QSettings for reuse in G5. | Light and dark checked offscreen. Live System Default switching confirmed on Windows. |
| G2 | **Complete.** Branded sidebar with a full wordmark, compact D1 symbol, Lucide icons, and remembered layout. | Both layouts tested, including the 949/950 px boundary. Owner approved the visual result. |
| G3 | **Complete.** Adaptive dashboard, journal activity, and optional read-only My Library preview. | Checked resizing, selection after sorting and editing, and clearing after deletion or restore. |
| G4 | **Core complete.** Full notebook beside the PDF and three focus modes. | Preserve drafts, page, zoom, and layout when changing modes. |
| G5 | **Core complete.** Settings, scaling, About, keyboard navigation, accessibility and shortcut customization. | Remaining native and end-to-end checks move to G7. |
| G6 | **Complete.** Protected saves, permanent IDs, draft recovery, backup retention and individual paper recovery. | Rerun the recovery suite after changes to persistence or recovery. |
| G7 | **Preview review.** Workflow continuity passed offscreen. | Review a history-free distribution and document outstanding native display checks before release. |

### Approved decisions

1. **Visual direction:** Refined Academic Futurism. Keep the reading surface calm and reserve futuristic accents for identity and navigation.
2. **Color:** Adaptive Academic Futurism with light, dark, and Windows system themes. Preserve original PDF colors.
3. **Typography:** Balance Orbitron headings, Segoe UI controls, and Source Serif 4 writing surfaces. Limit italics to intentional emphasis.
4. **Sidebar:** Group navigation into Workspace, Research, and Tools. Remember the user's preference for expanded or compact navigation.
5. **Dashboard:** Make returning to research the priority. Use clickable counts, Continue Reading, recent additions, and research activity rather than productivity scores.
6. **Library:** Pair the sortable table with an optional paper preview that adapts to available space.
7. **Paper Details:** Retain status-based opening tabs and keep identifying information visible.
8. **Focus:** Offer Reading, Writing, and Research modes with an F11 toggle.
9. **Research workspace:** Keep the PDF open beside the entire notebook, not just Notes.
10. **Search:** Add Ctrl+K global search and expandable filters using the library's matching logic.
11. **Settings:** Put everyday preferences first and group advanced controls by task.
12. **Accessibility:** Support independent text scaling, high contrast, keyboard navigation, and visible focus.
13. **Shortcuts:** Keep the reference synchronized with saved assignments and protect editing and help keys.
14. **Data protection:** Recover drafts, clean up failed saves, introduce stable identifiers, and distinguish manual from scheduled backups.
15. **Branding:** Use the flat D1 symbol, consistent outline icons, and MG Design attribution.
16. **Release testing:** Test real reading and writing sessions, both themes, scaling, keyboard access, and recovery.
17. **About and feedback:** Provide version and privacy information in 1.8. Add voluntary contact and feedback options before public release.

## Navigation and research

- **Sidebar:** Expand to icons and labels or collapse to labeled, keyboard-
  accessible icons with tooltips. Show the full wordmark or D1 symbol respectively.
  Keep Add Paper available throughout normal navigation.
- **Dashboard (implemented):** At 850 px or more of dashboard viewport width,
  Continue Reading gets about 65% and the right column holds Recently Added
  and Recent Research Activity. Below that width the sections stack. Count
  shortcuts reset the search and filters; sidebar navigation preserves them.
  Recently Added lists up to five papers by date added. Activity lists up to
  five journal entries by recorded timestamp, regardless of reading status.
  View Journal overrides the usual status-based tab. Keep the full history
  in the journal rather than truncating the stored entry to its preview.
- **Dashboard (future):** Show the last PDF page when available and let users
  hide optional sections. Only include note edits if actual edit dates are
  recorded. Never infer them from the date a paper was added.
- **Library:** The optional read-only preview follows single-row selection.
  The resizable splitter places it beside the table at 850 px or wider and
  below the table otherwise. Remember visibility separately from orientation.
  Preserve the selected paper when sorting or editing. Clear the preview if
  filtering hides it. Clear selection and the current row before replacing
  the library so the next record cannot silently take the old one's place.
  Future status shortcuts should filter this same library, not duplicate it.
- **Research:** Provide Search, Research Journal, and Tags. Global search
  (`Ctrl+K`) and advanced search share the same matching logic. Show matched
  fields and journal entries. Plan excerpts and combined filters for status,
  year range, tags, author, date added, PDF availability, and search scope.
- **Tools:** Export for ChatGPT and Backup & Restore. Keep Settings and About
  at the bottom of the sidebar.

G2 keeps the navy sidebar and cyan selection marker in both themes. Workspace
and Tools group the current actions. Settings sits near the bottom of the sidebar.
Research navigation remains planned. About sits below Settings. The compact palette menu and
Settings share the sidebar's theme preference.

The sidebar is 250 px expanded or 64 px compact. Below 950 px window width,
force compact mode without changing the saved preference. At 950 px and above,
restore that preference and allow the toggle button or Ctrl+B. G3 sizes
content using the remaining workspace width. Full-screen focus hides the main navigation.

### Paper workspace

**Implemented:** Paper Details keeps the title, author, status, and PDF toggle
above a horizontal splitter. One viewer sits on the left and one notebook on
the right. Overview, Discovery, Notes, Reading Journal, Final Review, and PDF
Text stay together. Hiding the viewer gives the notebook the full width.
Keep the current toolbar and proportions; the owner approved the layout.

Normal opens start with the PDF hidden and select Discovery for unread papers,
Reading Journal for active papers, or Final Review for completed papers.
Read PDF shows the viewer with Notes selected. View Journal opens the journal
regardless of status. A missing or unreadable attachment disables the PDF
toggle, not the notebook. Remembering the last tab is a future option.

**Notes** is one continuous, freeform editor per paper. Read and write the
existing `paper["notes"]` field, treating a missing value as empty. Overview
can show a short read-only preview. Keep one draft across tabs and focus modes;
show pending, saving, saved, or failed beside the editor. A status change must
not clear the draft or replace it with an older copy from the Edit Paper form.

**Reading Journal** keeps timestamped sessions in `reading_journal`. A reader
can jot down an idea in Notes mid-paragraph and later record progress and next
steps in the journal. Neither action should create or overwrite the other.
Keep both in library search, backups, and Markdown exports.

Use a scrollable notebook with multiline responses by default. Guided Review
shows one question at a time with progress, Previous, Next, and Skip. Both
modes edit the same draft. Switching modes must not discard or duplicate answers.
Keep Quick Add short, with optional details and overridable duplicate warnings.

### Adaptive focus modes

**Implemented:** Focus reuses the existing viewer, splitter, and editors.
Show PDF and Hide PDF still work independently in ordinary Paper Details.

| Mode | Workspace | Main controls |
| --- | --- | --- |
| Reading | PDF only | Page navigation, zoom, external reader |
| Writing | Centered notebook with comfortable line lengths | Text size, editing, save status |
| Research | PDF and notebook side by side | Resizable divider, separate PDF zoom and text size |

- Use `F11` to toggle focus. Hide navigation and global search, but keep the
  paper title, save state, and a visible Exit Focus control. Keep failures visible.
- Let `Esc` dismiss the active dialog first, then exit focus. Restore the previous
  layout, reading position, and draft. Remember each mode's layout locally.
- Enter focus explicitly. Default to Research when a PDF is readable and no
  preference exists. Remember the chosen mode, separate Writing and Research
  editor sizes (12–28 px), and a Research divider independent of normal mode.
  Preserve the original tab, window geometry, PDF visibility, and divider on exit.
- Reuse `QPdfDocument`, `QPdfView`, and `QSplitter`. Keep PDF Text separate
  for searching extracted text.
- If the PDF is missing or unreadable, fall back to Writing without replacing
  the user's preferred mode. Attachment changes are made outside focus.
- **Open decision:** Native search on rendered pages is separate from PDF Text
  search. Its scope and scheduling are not settled.

### G5.1: Smaller displays

Paper Details requests 95% of available desktop width and 90% of height,
capped at 1200 × 750 logical pixels. Below 1100 px of available screen width,
stack page navigation above zoom and focus selection above workspace controls.
At 1100 px or more, keep each toolbar on one row. Choose the layout when the
toolbar is created, not on each window resize.

Manual zoom should preserve the page, not necessarily the exact position
within it. The four simulated display sizes passed the G5.1 checks. Live
monitor changes and Windows scaling still need separate verification.

## Visual identity

Refined Academic Futurism: prioritize a calm reading surface, with geometric accents.
Use the flat D1 open-page N and bookmark, not a metallic finish. Credit MG
Design in About and documentation. The approved [D1 SVG](assets/icons/noetic-margins.svg)
renders at 40 logical pixels in compact mode, with a text N as a fallback.
The expanded wordmark pairs Orbitron with italic Source Serif 4. The remaining
type specifications below are design targets outside the sidebar.

| Element | Typeface |
| --- | --- |
| NOETIC and major headings | Orbitron SemiBold |
| Margins wordmark, quotations and intentional emphasis | Source Serif 4 Italic |
| Paper titles, questions and labels | Segoe UI Semibold |
| Navigation and controls | Segoe UI |
| Notes and journal prose | Source Serif 4 Regular |

Starting sizes at 100%: 22 px for NOETIC and page headings, 20 px for Margins,
18 px for section headings, 17 px for titles and research prose, 16 px for
questions, 15 px for navigation, 14 px for controls and tables, and 13 px for
supporting text. Scale these defaults rather than locking widget heights.

### Adaptive Academic Futurism palette

| Role | Light | Dark |
| --- | --- | --- |
| Workspace | `#F2F4F5` | `#05090D` |
| Sidebar | `#031D30` | `#031D30` |
| Sidebar text / accent | `#F2F4F5` / `#00D9EF` | `#F2F4F5` / `#00D9EF` |
| Research panels | `#FFFFFF` | `#101A22` |
| Primary text | `#031D30` | `#F2F4F5` |
| Secondary text | `#475E70` | `#BEC4C9` |
| Primary action / text | `#006AC2` / white | `#00D9EF` / `#031D30` |
| Selection accent | `#007E83` | `#00D9EF` |
| Decorative borders | `#BEC4C9` | `#354854` |
| Control borders | `#687C89` | `#80929E` |
| Keyboard focus | `#006AC2` | `#00D9EF` |
| Destructive actions | `#B42318` | `#FF7167` |

Check foreground and background contrast in each state before shipping.
Use meaningful status labels and icons, never color alone.

## Preferences and accessibility

### G5.2: Centralized Settings

The sidebar gear and the Settings shortcut (default `Ctrl+,`) open the same scrollable dialog. Appearance
groups theme, sidebar layout, and library preview visibility. Reading & Research
groups preferred focus mode and independent Writing and Research editor sizes.
Reuse existing local preferences so Settings and quick controls stay in sync.

Edits stay in the form until Save. Restore Defaults requires confirmation and
changes only the current form values. Cancel can still discard the reset. Never
clear the entire settings store: bookmarks and divider positions live there too.

### G5.3: Typography and interface scaling

Settings stores independent Interface Scale and Notebook Scale presets from
100% to 200% in 25-point steps. Both default to 100%. Calculate sizes from
base values so repeated changes do not compound. Keep the sidebar and PDF
controls stable and PDF zoom independent. Focus editor sizes temporarily
replace notebook sizing rather than multiplying it.

Dashboard actions, statistics, filters, and preview buttons reflow according
to the space their labels need. Stack panels when width is limited. Give the
preview its own scroll area and reserve at least 160 logical pixels for the
table so the preview cannot crowd out the paper list.

### Planned preferences and accessibility

Extend the current dialog as features become available. Keep everyday choices
first and group advanced controls by task, including Data & Backups and Accessibility.

- Start on the dashboard by default. Offer Resume Previous Workspace or Ask
  Each Time. Remember sidebar state, density, panel sizes, and collapsed sections.
  Restore documents, filters, journal position, and PDF page according to user choice.
- Consider larger controls, adjustable spacing, reduced motion, and comfortable or compact density.
- Check native Windows scaling and multiple monitors. Fine adjustments beyond the presets remain planned.
- Target applicable WCAG 2.2 AA criteria. Check contrast, reflow, focus visibility,
  accessible names, screen reader output, and logical keyboard order in actual widgets.
- Check that essential tasks and tooltips are accessible without a mouse.

### G5.6C: Adaptive high contrast

Use one shared list for both sidebar layouts and Settings. Store the user's
choice, not the palette resolved from Windows. Only System Default responds
to Qt color scheme and contrast changes. An unknown color scheme falls back
to light while still respecting the contrast preference.

Derive High Contrast Light and Dark from the standard palettes. Strengthen
boundaries and selections, use blue or yellow focus cues, and leave PDF
page colors unchanged. The app does not reproduce custom Windows palettes.

### G5.6B: Research forms and dialogs

Use the visible question as the accessible name for each Discovery, Final
Review, and journal response. This keeps the name in sync with wording and
numbering. Keep the names Qt derives from form labels where they work.
Name the PDF field explicitly because its label belongs to a row shared with
Browse. Give the standalone Notes editor a stable name independent of its text.

### G5.6A: Accessible names and keyboard focus

Use accessible names for the library controls and object names for styling.
Paper Details suppresses the native inner outline on tabs and buttons because
it crossed the labels on Windows. Keep a visible themed focus cue on each.

Both `previewScroll` and `aboutScroll` reserve a transparent 2 px border.
Only the color changes on focus, keeping the content in place. In About,
center the 72 px D1 mark on an 88 px sidebar-navy background so the off-white
letter stays visible in either theme without changing the SVG.

### G5.6D: Customizable shortcuts

Store bindings under stable action IDs, not the key combinations themselves.
Settings records one combination per action. Validate the entire draft on Save
so users can swap keys. Reject duplicates and combinations outside the
[allowed set](GUIDE.md#customize-shortcuts). Individual and group resets
remain drafts until saved.

Keep F1 fixed as a way to find changed bindings. Keep contextual commands
outside the editable registry. If stored assignments are invalid, start with
the complete default set instead of applying a partial mapping.

### G5.5: Keyboard shortcuts

The [main-window shortcuts](GUIDE.md#keyboard-shortcuts) share one registry.
Reject duplicate sequences there. Pause Add Paper, Export, and Toggle Sidebar
in editable fields. Keep PDF Text search and focus mode local to Paper Details.
Use arrow keys within the library table and Tab to leave it.

F1 and the sidebar keyboard icon open one read-only reference. Generate the
main list from registered keys and labels. Update the contextual sections
manually when those bindings change. Use Lucide Keyboard and Info for
Shortcuts and About to match the rest of the sidebar.

### Proposed shortcuts

Context-aware Ctrl+S and active-view scaling with Ctrl+Plus, Ctrl+Minus,
and Ctrl+0 remain proposals. Preserve standard editing shortcuts, including
undo and redo, when adding new bindings.

## About, support, and feedback

- **G5.4 implemented:** The sidebar, compact information icon, and Settings
  open one scrollable About dialog. The window that launched it is the parent
  so Settings can stay open with its unsaved choices intact. Use the existing
  logo, theme, and interface scale. Show the preview version, mission, MG Design
  credit, local storage and sharing practices, and open-source acknowledgments.
  Place **Development Transparency** between privacy and acknowledgments.
  Credit OpenAI Codex for development assistance and distinguish that help
  from the app's local file export, which does not call an AI service.
- **Before public release:** Add verified repository and support links for bug
  reports, feature requests, general feedback, and developer contact. Consider
  GitHub Issues and a dedicated email address. Label public channels clearly.
  Let users review and copy the version and basic diagnostics themselves.
- **Later, only if useful:** Consider an integrated feedback form. Never
  automatically send papers, notes, personal information, or library contents.
  No hosting or account system is required for the planned links.

## Saving and recovery

### G6.1 research protection principles

The CLI and desktop share `prepare_library()`, `load_backup()` and `save_papers()`.
Normalize a deep copy so original records and unknown fields survive validation.
The CLI also prepares its startup data in memory. Its modifying actions each
run once on a draft; retry repeats the save, not the action. The CLI compares
disk contents before saving. This check is not a lock.

`write_verified()` stages bytes beside the destination, flushes, syncs and
reads them back. Before replacement, preserve the exact previous bytes under
a timestamped backup name or, if invalid, a separate recovery name excluded
from normal restore. Never replace an existing backup. Attempt cleanup in
`finally`; interruption or cleanup errors can still leave a temporary file.

The following principles guide future changes:

1. **Preserve the research.** Never discard a record, field, journal entry or PDF to make validation pass. Keep unknown metadata. Reading a library must not trigger a rewrite.
2. **Use one compatibility policy.** Both interfaces should share validation in `paper_library.py`. Check both the proposed library and the previous version that will become a backup. A supported saved library must pass the same checks used for restoration.
3. **Keep originals intact.** Preserve legacy source bytes before conversion. Only normalize unambiguous older formats on a copy. Report ambiguous values by record and field; never guess a year or reading status. Distinguish a recovery copy of unreadable data from a validated backup.
4. **Protect before replacing.** Stage and verify complete output in a unique file beside the destination. For an existing library, secure the previous version before replacement. Never publish a partial backup or overwrite an existing backup. A first save has no previous version.
5. **Fail visibly and allow retry.** On failure, keep the original and the user's draft, report the failing step, and remove only temporary files created by that operation. Report cleanup failures without hiding the original error. Confirm success only after replacement.
6. **Prove recovery.** Exercise save, reload and confirmed restore with disposable data, including legacy records and simulated failures. Never test recovery on personal research.

### G6.2 record identity

Use a lowercase UUID4 string in `paper_id` to identify a library record, not
the publication. Duplicate citations can carry different notes. Do not derive
identity from titles, DOIs, PDF paths, or display positions.

Both interfaces use `assign_missing_ids()` on new records and confirmed
restores. The CLI's explicit migration runs on a protected draft. Validation
accepts a missing key for compatibility but rejects malformed or duplicate
IDs. Never generate IDs when browsing or previewing. Repeated restores of
an ID-less backup can produce different IDs; do not infer a draft match from
the citation. Keep table row mapping, PDF bookmarks and exports unchanged.

### G6.3 desktop draft recovery

- Keep one local snapshot per paper UUID and editor. Store the original field
  values alongside the draft so recovery can detect changes without relying
  on titles, row positions or timestamps. Never silently take over a prior draft.
- Notes, Discovery, Reading Journal and Final Review share two timers: restart
  the two-second idle timer on each edit, but let the 15-second timer run
  during continuous typing. Checkpoint on hide and before saving. Keep the
  three-second Notes autosave independent of snapshots.
- Offer a nonblocking startup notice. Recovery opens a separate editor without
  autosave. Compare changed fields side by side, start the resolution with
  saved text, and require confirmation. Journal entries append instead.
- Recheck the draft and library before saving. Use the normal protected save
  path before removing the snapshot. Later, copy and export are nondestructive.
- Pair text status with a theme accent. Allow Markdown export or copying when
  the original ID is missing. For unreadable files, show the filename and error,
  allow folder access and refresh, and disable recovery, copying, export and discard.

### G6.4 backup classification and retention

- Keep backup JSON unchanged for both interfaces. Put the category after the
  timestamp so existing date sorting and older libraries remain usable. Treat
  timestamp-only names as Legacy and unfamiliar names as Unknown. Never infer
  eligibility from age alone.
- Manual copies and Protected copies are outside automatic retention. Protect
  pre-delete, pre-restore and desktop research recovery copies. Protecting an
  individual Automatic or Scheduled copy changes its filename, not its contents.
- The desktop timer checks every 30 minutes, retrying after one minute while
  a modal dialog is open. Compare saved bytes against the latest scheduled
  copy. Skip missing, empty or unchanged libraries. Keep pre-change backups
  independent of this timer.
- Cleanup is opt-in. Keep the newest 30 Automatic and 20 Scheduled valid
  copies by default, adjustable separately from 1 to 1,000. Confirm enabling
  cleanup or lowering an active limit. Restore Defaults turns cleanup off.
- Preview and maintenance share candidate selection. Preview never deletes.
  Only a newly verified scheduled copy can trigger pruning. Skip damaged
  copies and exclude manual, protected, legacy and unknown files. Stop if
  the library or verified copy changes; report errors without blocking work.
- Keep manual deletion separate and confirmed. Show total storage and
  protection counts independently of the selected category filter.

### G6.5 individual paper recovery

- Store each move in a separate versioned local JSON file. A record UUID
  identifies the deletion event; the paper UUID identifies the research.
  Preserve the complete paper and a timezone-aware deletion timestamp.
- Both interfaces verify the record before a protected library save. Reuse
  the record on retry within the same operation. Prefer an extra recovery
  record over losing research if the move is interrupted.
- Compare active ID conflicts, never overwrite them, and warn on DOI or
  title/year matches. Restore as Copy generates a new ID. PDFs and drafts
  stay in place. Remove the record only after saving; report cleanup failure
  separately.
- Give the desktop bin its own searchable workspace. Put permanent actions
  under Manage. Emptying requires typing EMPTY and covers filtered-out
  records too. Preserve unreadable files and report partial failures.
- Keep indefinitely by default. Allow 30, 60, 90, 180 or 365 days from
  deletion. Confirm activation or shortening with the current eligible count.
  Use the desktop maintenance timer independently of backup pruning.
  Skip active UUIDs, recheck records before removal and stop on errors.

### G6.6 recovery guarantees and tests

- Validate JSON and paper structure at the shared loading boundary. Normalize
  supported older values in memory without rewriting files during inspection.
- Use a stable journal recovery UUID across snapshots and store it with the
  saved entry. Derive a repeatable ID for legacy drafts. Do not deduplicate
  research by text or assume old entries without IDs can be matched.
- Categorize temporary writes. Report possible interruptions on startup;
  the 24-hour age distinction is informational, never permission to delete.
- Keep [recovery tests](GUIDE.md#run-the-recovery-tests) isolated. Terminate
  disposable processes before and after replacement, then check disk state
  across fresh processes. This does not simulate hardware power loss.

### G6 delivery order

G6.1 reliable saves and compatibility → G6.2 stable paper IDs → G6.3 draft
recovery → G6.4 backup classification and retention → G6.5 recycle bin →
G6.6 recovery testing. Paper history and advanced previews remain candidates.

### Longer-term behavior

Save after idle time, on manual request, and before switching papers or tabs
or closing. Show pending, saving, saved, and failed states. On failure, keep
the draft, explain the problem, and allow retry. Do not silently navigate away.

Confirm destructive actions, back up before deletion or restoration, and
validate backups before applying them. Removing a paper must never automatically
delete its PDF. Library backups contain paths, not PDF files. Paper history,
journal recovery and advanced restoration previews remain candidates.

## Keyboard activation (G7.5A)

People who tab to a button should be able to press Enter without knowing
Qt's Space shortcut. One application event filter handles Return and keypad
Enter on focused, enabled push buttons. Consume repeated presses without
clicking again. Leave Space, text editing and table navigation to Qt.

## Checks before release

The initial Windows walkthrough covered Narrator, keyboard navigation,
scaling and high contrast on one setup. Keep the broader checklist below:
app themes are distinct from live Windows contrast changes, and simulated
scale factors do not establish multi-monitor compatibility.

- Open a paper with existing notes, write beside its PDF, switch to the journal,
  and return. Verify the draft, PDF page, and zoom survive. Reopen after saving
  and verify both the notes and the separate journal entry.

- Start with empty and older libraries. Confirm browsing does not write data.
- Complete a paper search, open a result, and return with filters intact.
- Switch editing and focus modes without losing text, reading position, or selection.
- Test full keyboard-only research sessions, Narrator, warning and recovery
  dialogs, live Windows high contrast, multiple monitors, Windows display
  scaling, and consistent dialog typography at 200% app scale.
- Simulate a failed save and recover the draft. Test restoration on disposable data.
- Verify exports remain local and exclude PDF paths and extracted text.
