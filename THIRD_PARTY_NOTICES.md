# Third-party notices: Noetic Margins 2.0 Preview 2

The [application license](LICENSE.md) does not replace third-party licenses.
For [Preview 2](https://github.com/matthewgraham785/noetic-margins/releases/tag/v2.0.0-preview.2),
read this update alongside the earlier notice bundled in Setup.
Download Noetic-Margins-Qt-Notices.zip for supplemental texts and inventories.

## Qt libraries and recipient rights

This preview uses Qt, PySide6 and Shiboken under the LGPLv3
distribution route. See [LGPLv3](assets/licenses/LGPL-3.0-only.txt) and
[GPLv3](assets/licenses/GPL-3.0-only.txt). Recipients may modify or replace
covered libraries and reverse engineer for debugging those modifications.
With the app closed, work on a copy of the whole installation. Replace
the relevant DLLs under `_internal/PySide6` or `_internal/shiboken6` with
interface-compatible Windows x64 builds, preserving filenames and plugin
subdirectories. Run the copied EXE and check the changed library loads.
See the [source inventory and checksums](assets/licenses/Qt-sources.txt).
Use Noetic-Margins-Preview-2-Qt-sources.zip **and** Qt-PDF-source-supplement.zip.
Follow the supplement README to apply the matching PDF and Chromium sources.
The base archive alone predates the shipped PDF revision.

## Notices bundled in the audit candidate

The following texts are in the source tree and were found under the Windows
build's `_internal/assets/licenses` directory. Preserve the complete files.

- [Lucide and Feather](assets/licenses/Lucide-LICENSE.txt): Lucide Contributors
  and Cole Bemis; ISC and MIT notices.
- [Orbitron](assets/licenses/Orbitron-OFL.txt): The Orbitron Project Authors,
  SIL Open Font License 1.1; reserved font name Orbitron.
- [Source Serif 4](assets/licenses/SourceSerif4-OFL.txt): The Source Serif 4
  Project Authors, SIL Open Font License 1.1.

## Windows runtime and build inventory

| Component | Terms and distribution work |
|---|---|
| [CPython 3.14.5](assets/licenses/Python-3.14.5.txt) | Python distribution license and embedded notices including libffi and bzip2. |
| [pypdf 7.4.0](assets/licenses/pypdf-LICENSE.txt) | BSD-3-Clause. License from the installed wheel. |
| [PySide6, Shiboken6 and Qt](https://doc.qt.io/qtforpython-6/) 6.12.1 | Review every shipped module and plugin separately. For LGPLv3 components include prominent notice, GPLv3 and LGPLv3 texts, corresponding source access and replacement instructions. |
| [Qt PDF 6.140.0](https://doc.qt.io/qt-6/qtpdf-licensing.html) and PDFium | [PDFium, Chromium and embedded notices](assets/licenses/QtPDF-6.140.0-notices.txt). This software is based in part on the work of the Independent JPEG Group. |
| Qt 6.12.1 modules | [Module and plugin source acknowledgments](assets/licenses/Qt-6.12.1-notices.txt), including optional components. |
| [Qt Virtual Keyboard](https://doc.qt.io/qt-6/qtvirtualkeyboard-index.html) | GPLv3 or commercial. Present in an earlier test build; excluded from the public Windows installer. |
| [PyInstaller 6.22.3](assets/licenses/PyInstaller-6.22.3.txt) | Build tool and bootloader; see the GPL exception and [Apache 2.0](assets/licenses/Apache-2.0.txt) for applicable files. |
| [Inno Setup 6.7.3](assets/licenses/Inno-Setup-6.7.3.txt) | Installer created with Inno Setup by Jordan Russell and Martijn Laan. Preserve embedded credits. |
| Other runtime files | OpenSSL 3.0.20 (Apache 2.0), libffi, codecs, Expat and Unicode data. The compliance candidate uses Windows' UCRT and the separately installed Microsoft x64 runtime. Earlier builds included local Microsoft DLLs and software OpenGL. |

The candidate includes Qt Core, GUI, Widgets, Network, SVG, PDF and PDF
Widgets, Qt translations and plugins for platforms, styling, touch, network,
TLS, icons and image formats. The installed PySide6 PDF wheel is 6.12.1.140.
Do not infer PDFium or codec notices from the Qt wrapper's license.

## Maintainer checklist for future builds

1. Confirm native touch and assistive input on Windows. Review prior
   distribution separately; changing a future build does not change earlier copies.
2. Inventory the final executable archive, DLLs, plugins and installer against
   exact upstream versions. Include required unmodified notices in both the
   release and installed application. Test that recipients can find them.
3. For LGPL components, document and test library replacement, provide the
   applicable corresponding source and installation information, and preserve
   reverse engineering rights for debugging library modifications. Review
   [Qt's guidance](https://www.qt.io/development/open-source-lgpl-obligations)
   and the [LGPLv3 terms](https://www.gnu.org/licenses/lgpl-3.0.html).
4. Review the final application license and distribution obligations before
   releasing source or binaries. Record the exact versions and verified files.
