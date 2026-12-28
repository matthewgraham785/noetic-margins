# Noetic Margins Preview 2: Windows x64 Qt source candidate

Internal review only. This is not a claim of complete source delivery.
The source archive includes the six upstream tarballs and Qt-sources.txt.
Check each SHA-256 against that manifest before extracting into separate
directories. Each upstream component retains its own license.

## How the inputs map to the build

- PySide6 Essentials 6.12.1: Qt Base (Core, GUI, Widgets, Network and
  plugins), SVG, Image Formats and Translations. The Windows package also
  uses Qt for Python bindings from pyside-setup.
- PySide6 PDF 6.12.1.140: the bindings come from pyside-setup; Qt PDF
  and PDF Widgets 6.140.0 come from Qt WebEngine, including its Chromium
  and PDFium sources. The full WebEngine runtime is not bundled.
- Shiboken6 6.12.1: pyside-setup. See setup.py, build_scripts,
  coin_build_instructions.py, coin/instructions and create_wheels.py.

The build used installed wheels, not locally compiled Qt. All 136 files
under the candidate's PySide6 and shiboken6 folders matched installed RECORD
hashes. This verifies the packaged bytes against local metadata, not the
vendor's source-to-binary build or its configuration.

## Testing replacement

Close the app. Copy the entire program folder to a writable test directory.
Keep the original intact. Use disposable research and separate preferences.
Replace the relevant files under _internal/PySide6 or _internal/shiboken6
with ABI-compatible x64 shared libraries. Keep plugin paths unchanged.
Use a matched set of libraries, plugins and bindings where required. Do
not overwrite unrelated files or install excluded plugins. Start the copy
and inspect loaded module paths and versions. Test PDF, input and restart.

## Before public distribution

Confirm matching upstream configuration, patches, installation information
and any additional build inputs. Include any missing material. Publish the
reviewed sources and checksums alongside the exact binary at no extra charge.
Verify access without signing in, and keep corresponding sources available
for each distributed version. Review earlier shared binaries separately.
