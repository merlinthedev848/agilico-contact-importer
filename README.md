# agilico-contact-importer

## What it is
Agilico Contact Importer is a Python utility for importing contact data into Agilico/Perfex CRM workflows.

## What it does
- Reads contact/source data and prepares it for CRM import.
- Provides a scriptable import flow (`app.py`) for repeatable contact ingestion.
- Uses Python dependencies listed in `requirements.txt`.

## How it's used
- Create a Python environment and install deps: `pip install -r requirements.txt`.
- Configure the source data/CRM settings required by `app.py` (see script/config in repo).
- Run `python app.py` to perform the import.

## Notes
# Agilico Contact Importer - Lite

A safeguarded Windows desktop application built with Python and Tkinter that automates batch contact imports from CSV files into the Agilico Customer Portal (`https://customerportal.hp2k.co.uk/`) using Selenium WebDriver.

---

## Overview & Architecture

Agilico Contact Importer - Lite is a standalone Windows GUI tool (non-server) designed for engineers and administrators onboarding customer phonebook directories.

### Module Structure

- **`app.py`**: Tkinter desktop GUI, live metric cards, CSV Inspector modal, pre-flight test login, background worker orchestration, Windows sleep prevention (`SetThreadExecutionState`), and timestamped activity logging.
- **`browser_engine.py`**: Selenium WebDriver factory for Microsoft Edge, Google Chrome, and Mozilla Firefox (with headless/lock-safe anti-throttling flags and automatic browser fallback), overlay dismissal, and resilient DOM input/click helpers.
- **`csv_engine.py`**: Multi-encoding (`utf-8-sig`, `utf-8`, `utf-16`, `cp1252`, `latin-1`, `iso-8859-1`) and delimiter-sniffed (`,`, `\t`, `;`, `|`) CSV reader, smart column auto-discovery, `O(n)` deduplication, pre-flight quality auditing, and report export.
- **`normalizer.py`**: Phone number normalization (Excel `.0` float cleanup, UK leading-`0` and `+44`/`0044` standardization, non-UK international preservation), `Mobile` vs `Work` classification, validation, and CSV formula-injection sanitization.
- **`models.py`**: Typed data structures (`ContactItem`, `ContactDict`, `SkippedRecord`) and `ImportStoppedException`.
- **`constants.py`**: Brand UI color tokens, portal endpoint URL, pre-compiled regexes, Windows power-state flags, and cached XPath selectors.
- **`tests/test_importer.py`**: Unit and functional tests covering normalization, CSV sanitization, UTF-16 ingestion, auditing, and export generation.

---

## Core Features

- **Pre-Flight CSV Inspector & Quality Audit**:
  - Live metric badges for total contacts, valid/unique contacts, duplicates/skipped records, and GDPR isolation status.
  - Flags exact duplicates, duplicate display names, shared phone numbers, and missing/invalid numbers before any browser session starts.
  - Supports flexible column mapping and **Auto-Combine (`Mobile > Work > Home`)** number priority.
- **GDPR Multi-Tenant Lockout & Pre-Flight Test Login**:
  - **Test Login** validates portal credentials and checks for multi-tenant switcher permissions (`/Account/ChangeTenant`), blocking multi-tenant accounts to prevent cross-tenant data leakage.
  - Clears the password from the UI state as soon as a login or import thread starts and never logs plaintext passwords.
- **Resilient Two-Pass Portal Automation**:
  - Supports Microsoft Edge (default), Google Chrome, and Mozilla Firefox, including **Headless / Lock-Safe** mode for uninterrupted runs when the workstation is locked.
  - Creates the contact record, adds the phone number via the `ContactNumbers/Add` modal with automatic `Mobile` (`07...` / `+447...`) or `Work` classification, and verifies creation on the portal.
  - Configurable pacing (`Fast`, `Normal`, `Slow`) and contact count limits.
- **Audit & Recovery Exports**:
  - Exports skipped portal duplicates (`skipped_existing_contacts_*.csv`), remaining unimported rows if stopped (`unprocessed_contacts_*.csv`), and a structured sign-off report (`import_audit_summary_*.json`) with formula-injection sanitization.

---

## CSV Format

Standard RFC 4180 CSV and TSV/semicolon/pipe-delimited files are supported. Header names are matched case-insensitively:

- **First Name**: `First Name`, `First`, `Forename`, `Given`, `FName`
- **Last Name**: `Last Name`, `Last`, `Surname`, `Family`, `LName`
- **Display Name**: `Display Name`, `Full Name`, `Contact Name`, `Contact` *(auto-generated from First + Last if omitted; padded to 5 characters minimum if needed)*
- **Number**: `Number`, `Phone`, `Mobile`, `Tel`, `Telephone`, `Direct`, `Cell`

### Example

```csv
First Name,Last Name,Display Name,Number
Jane,Smith,Jane Smith,07123456789
John,Doe,John Doe,01234567890
```

---

## Prerequisites & Setup

- **OS**: Windows 10 / Windows 11
- **Python**: Python 3.12+ (with Tkinter included)
- **Browser**: Microsoft Edge, Google Chrome, or Mozilla Firefox

### Install & Run from Source

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

### Configuration

- Non-sensitive user preferences (last username, browser choice, import speed) are stored locally in the user config file managed by `app.py`. No `.env` file or API keys are required.

---

## Testing

Run the unit and functional test suite with Python's built-in `unittest` runner:

```powershell
python -m unittest discover -s tests -v
```

---

## Building the Standalone Executable

Run `build.bat` or invoke PyInstaller directly to compile a single-file Windows executable with bundled icons:

```powershell
pyinstaller --clean --noconfirm --onefile --noconsole --collect-all selenium --add-data "logo.png;." --add-data "logo.ico;." --icon=logo.ico --name "Agilico Contact Importer - Lite" app.py
```

Output binary:

```text
dist/Agilico Contact Importer - Lite.exe
```
