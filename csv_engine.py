"""
Agilico Contact Importer - Lite
CSV Processing, Encoding Handling, Column Discovery, and Export Engine.
"""

import csv
import io
import json
import os
from datetime import datetime
from typing import Any

from constants import RE_CLEAN_PHONE
from normalizer import clean_string, is_valid_phone_number, normalize_phone_number, sanitize_csv_cell


class CSVEngine:
    """Handles high-throughput CSV ingestion, column discovery, and CSV reporting."""

    ENCODINGS_TO_TRY = (
        "utf-8-sig",
        "utf-8",
        "utf-16",
        "utf-16-le",
        "utf-16-be",
        "cp1252",
        "latin-1",
        "iso-8859-1",
    )

    @classmethod
    def _read_text_with_detected_encoding(cls, csv_path: str) -> str | None:
        """Detects file encoding via BOM + 64KB sample before reading the full file once."""
        with open(csv_path, "rb") as fb:
            raw_sample = fb.read(65536)
        if not raw_sample:
            return None

        bom_encoding: str | None = None
        if raw_sample.startswith(b"\xef\xbb\xbf"):
            bom_encoding = "utf-8-sig"
        elif raw_sample.startswith(b"\xff\xfe"):
            bom_encoding = "utf-16-le"
        elif raw_sample.startswith(b"\xfe\xff"):
            bom_encoding = "utf-16-be"

        candidates = (bom_encoding,) if bom_encoding else cls.ENCODINGS_TO_TRY
        for enc in candidates:
            if not enc:
                continue
            try:
                decoded_sample = raw_sample.decode(enc)
                if "\x00" in decoded_sample:
                    continue
                with open(csv_path, mode="r", encoding=enc) as f:
                    return f.read()
            except (UnicodeDecodeError, Exception):
                continue
        return None

    @classmethod
    def read_contacts_csv(
        cls,
        csv_path: str,
        custom_mapping: dict[str, str] | None = None,
    ) -> tuple[list[dict[str, Any]], list[str], list[str], dict[str, str]]:
        """
        Reads CSV file with multi-encoding detection, delimiter sniffing, smart column mapping,
        and intelligent Display Name synthesis.

        Returns:
            Tuple of (contacts_list, headers_list, number_candidates, active_mapping)
        """
        contacts: list[dict[str, Any]] = []
        headers: list[str] = []
        number_candidates: list[str] = []
        active_mapping: dict[str, str] = {}

        if not csv_path or not os.path.exists(csv_path):
            return contacts, headers, number_candidates, active_mapping

        raw_text = cls._read_text_with_detected_encoding(csv_path)
        if not raw_text:
            return contacts, headers, number_candidates, active_mapping

        # Determine delimiter using csv.Sniffer or fallback to comma
        try:
            sample = raw_text[:4096]
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
            delimiter = dialect.delimiter
        except Exception:
            delimiter = ","

        csv_file = io.StringIO(raw_text.strip())
        reader = csv.DictReader(csv_file, delimiter=delimiter)
        if not reader.fieldnames:
            return contacts, headers, number_candidates, active_mapping

        headers = list(reader.fieldnames or [])

        # Smart automatic column discovery
        fn_col = None
        ln_col = None
        dn_col = None

        for h in headers:
            if not h:
                continue
            hn = h.strip().lower().replace("_", " ").replace("-", " ").replace(".", "")
            is_ext = any(
                x in hn
                for x in [
                    "extension", "ext", "virtual", "fax", "pin", "id", "zip", "code",
                    "email", "mail", "address", "street", "city", "town", "county",
                    "country", "post", "company", "org", "dept", "department",
                    "title", "role", "note",
                ]
            )
            if any(k in hn for k in ["first", "forename", "given", "fname"]) and not fn_col:
                fn_col = h
            elif any(k in hn for k in ["last", "surname", "family", "lname"]) and not ln_col:
                ln_col = h
            elif any(k in hn for k in ["display", "full name", "contact name", "contact"]) and not dn_col:
                dn_col = h

            if not is_ext and any(k in hn for k in ["number", "phone", "mobile", "tel", "cell", "direct", "telephone", "work", "home"]):
                number_candidates.append(h)

        def num_priority(c: str) -> int:
            cl = c.lower()
            if "mob" in cl or "cell" in cl:
                return 0
            if "work" in cl or "office" in cl or "direct" in cl:
                return 1
            if "home" in cl or "tel" in cl or "phone" in cl or "num" in cl:
                return 2
            return 3

        number_candidates.sort(key=num_priority)
        auto_num_label = "⭐ Auto-Combine (Mobile > Work > Home)" if len(number_candidates) > 1 else (number_candidates[0] if number_candidates else "(None)")

        # Default mapping configuration
        active_mapping = {
            "first_name": fn_col or "(None)",
            "last_name": ln_col or "(None)",
            "display_name": dn_col or "(Auto Generate)",
            "number": auto_num_label,
        }
        if custom_mapping:
            active_mapping.update(custom_mapping)

        fn_col_name = active_mapping.get("first_name")
        ln_col_name = active_mapping.get("last_name")
        dn_col_name = active_mapping.get("display_name")
        num_setting = active_mapping.get("number")

        for idx, row in enumerate(reader, start=1):
            first_name = clean_string(row.get(fn_col_name, "")) if fn_col_name not in ("(None)", None) else ""
            last_name = clean_string(row.get(ln_col_name, "")) if ln_col_name not in ("(None)", None) else ""
            display_name = clean_string(row.get(dn_col_name, "")) if dn_col_name not in ("(None)", "(Auto Generate)", None) else ""

            # Extract phone number based on auto-priority or user mapping
            phone_number = ""
            if num_setting and ("Auto-Combine" in num_setting or num_setting == "(Auto Priority)"):
                for nc in number_candidates:
                    raw_n = clean_string(row.get(nc, ""))
                    if raw_n:
                        phone_number = normalize_phone_number(raw_n)
                        break
            elif num_setting and num_setting not in ("(None)", None):
                phone_number = normalize_phone_number(clean_string(row.get(num_setting, "")))

            # Intelligently synthesize Display Name to prevent portal uniqueness rejection:
            # Formats as "Display Name First Last" (e.g. "Diego John Smith", "Diego Jane Doe")
            if display_name:
                dn_lower = display_name.lower()
                parts = []
                if first_name and first_name.lower() not in dn_lower:
                    parts.append(first_name)
                if last_name and last_name.lower() not in dn_lower:
                    parts.append(last_name)
                if parts:
                    display_name = f"{display_name} {' '.join(parts)}".strip()
                elif not first_name and not last_name and phone_number and phone_number not in display_name:
                    display_name = f"{display_name} {phone_number}".strip()
            else:
                if first_name and last_name:
                    display_name = f"{first_name} {last_name}".strip()
                elif first_name:
                    display_name = first_name
                elif last_name:
                    display_name = last_name
                elif phone_number:
                    display_name = f"Contact {phone_number}"
                else:
                    display_name = f"Contact {idx}"

            # Enforce 5-character minimum requirement for portal form fields
            if display_name and len(display_name) < 5:
                display_name = display_name.ljust(5)

            if first_name and not last_name and len(first_name) < 5:
                first_name = first_name.ljust(5)

            if first_name or last_name or display_name or phone_number:
                contacts.append({
                    "row_num": idx,
                    "first_name": first_name,
                    "last_name": last_name,
                    "display_name": display_name,
                    "number": phone_number,
                })

        return contacts, headers, number_candidates, active_mapping

    @classmethod
    def save_contacts_to_csv(cls, csv_path: str, contacts: list[dict[str, Any]]) -> bool:
        """Saves edited contacts list to CSV with safe UTF-8-sig encoding."""
        try:
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                fieldnames = ["First Name", "Last Name", "Display Name", "Number"]
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for c in contacts:
                    writer.writerow({
                        "First Name": sanitize_csv_cell(c.get("first_name", "")),
                        "Last Name": sanitize_csv_cell(c.get("last_name", "")),
                        "Display Name": sanitize_csv_cell(c.get("display_name", "")),
                        "Number": sanitize_csv_cell(c.get("number", "")),
                    })
            return True
        except Exception:
            return False

    @staticmethod
    def contact_identity_key(contact: dict[str, Any]) -> tuple[str, str, str, str]:
        """Builds a canonical O(1)-hashable identity tuple for a contact."""
        fn = clean_string(contact.get("first_name", "")).lower()
        ln = clean_string(contact.get("last_name", "")).lower()
        dn = clean_string(contact.get("display_name", "")).lower()
        clean_num = RE_CLEAN_PHONE.sub("", clean_string(contact.get("number", "")))
        return (fn, ln, dn, clean_num)

    @classmethod
    def deduplicate_contacts(
        cls, contacts: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Single-pass O(n) deduplication returning (unique_contacts, duplicate_contacts)."""
        seen_identities: set[tuple[str, str, str, str]] = set()
        unique: list[dict[str, Any]] = []
        duplicates: list[dict[str, Any]] = []
        for c in contacts:
            key = cls.contact_identity_key(c)
            if key in seen_identities:
                duplicates.append(c)
            else:
                seen_identities.add(key)
                unique.append(c)
        return unique, duplicates

    @classmethod
    def audit_contacts(cls, contacts: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Pre-flight CSV quality & readiness audit.
        Detects missing/invalid phone numbers, duplicate Display Names, and shared phone numbers.
        """
        unique_contacts, exact_duplicates = cls.deduplicate_contacts(contacts)
        seen_display_names: dict[str, int] = {}
        seen_numbers: dict[str, int] = {}
        duplicate_display_names: list[int] = []
        duplicate_numbers: list[int] = []
        missing_numbers: list[int] = []
        invalid_numbers: list[int] = []

        for c in unique_contacts:
            row_num = int(c.get("row_num", 0))
            dn_key = clean_string(c.get("display_name", "")).lower()
            if dn_key:
                if dn_key in seen_display_names:
                    duplicate_display_names.append(row_num)
                else:
                    seen_display_names[dn_key] = row_num

            num = clean_string(c.get("number", ""))
            if not num:
                missing_numbers.append(row_num)
            else:
                if not is_valid_phone_number(num):
                    invalid_numbers.append(row_num)
                clean_num = RE_CLEAN_PHONE.sub("", num)
                if clean_num:
                    if clean_num in seen_numbers:
                        duplicate_numbers.append(row_num)
                    else:
                        seen_numbers[clean_num] = row_num

        return {
            "total": len(contacts),
            "unique_count": len(unique_contacts),
            "exact_duplicate_count": len(exact_duplicates),
            "exact_duplicates": exact_duplicates,
            "missing_number_rows": missing_numbers,
            "invalid_number_rows": invalid_numbers,
            "duplicate_display_name_rows": duplicate_display_names,
            "duplicate_number_rows": duplicate_numbers,
        }

    @classmethod
    def _export_csv_rows(
        cls,
        prefix: str,
        fieldnames: list[str],
        rows: list[dict[str, Any]],
        csv_path: str,
        require_existing_csv: bool = False,
    ) -> str | None:
        """Shared helper to export timestamped CSV reports alongside the source CSV."""
        if not rows:
            return None
        try:
            use_csv_dir = bool(csv_path) and (not require_existing_csv or os.path.exists(csv_path))
            orig_dir = os.path.dirname(os.path.abspath(csv_path)) if use_csv_dir else os.getcwd()
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            export_path = os.path.join(orig_dir, f"{prefix}_{timestamp}.csv")

            with open(export_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
            return export_path
        except Exception:
            return None

    @classmethod
    def export_skipped_contacts(cls, skipped_list: list[dict[str, Any]], csv_path: str) -> str | None:
        """Exports any skipped portal duplicates to skipped_existing_contacts_[timestamp].csv."""
        rows = [
            {
                "Row": c.get("row_num", ""),
                "First Name": sanitize_csv_cell(c.get("first_name", "")),
                "Last Name": sanitize_csv_cell(c.get("last_name", "")),
                "Display Name": sanitize_csv_cell(c.get("display_name", "")),
                "Number": sanitize_csv_cell(c.get("number", "")),
                "Reason": c.get("reason", "Already exists on customer portal"),
            }
            for c in skipped_list
        ]
        return cls._export_csv_rows(
            "skipped_existing_contacts",
            ["Row", "First Name", "Last Name", "Display Name", "Number", "Reason"],
            rows,
            csv_path,
            require_existing_csv=True,
        )

    @classmethod
    def export_remaining_contacts(cls, contacts: list[dict[str, Any]], completed_count: int, csv_path: str) -> str | None:
        """Exports any unimported contacts from the CSV to unprocessed_contacts_[timestamp].csv."""
        remaining = contacts[completed_count:]
        rows = [
            {
                "First Name": sanitize_csv_cell(c.get("first_name", "")),
                "Last Name": sanitize_csv_cell(c.get("last_name", "")),
                "Display Name": sanitize_csv_cell(c.get("display_name", "")),
                "Number": sanitize_csv_cell(c.get("number", "")),
            }
            for c in remaining
        ]
        return cls._export_csv_rows(
            "unprocessed_contacts",
            ["First Name", "Last Name", "Display Name", "Number"],
            rows,
            csv_path,
            require_existing_csv=False,
        )

    @classmethod
    def export_import_summary(cls, summary: dict[str, Any], csv_path: str) -> str | None:
        """Exports a structured JSON audit summary for customer sign-off."""
        try:
            orig_dir = os.path.dirname(os.path.abspath(csv_path)) if csv_path and os.path.exists(csv_path) else os.getcwd()
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            export_path = os.path.join(orig_dir, f"import_audit_summary_{timestamp}.json")
            with open(export_path, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2, default=str)
            return export_path
        except Exception:
            return None
