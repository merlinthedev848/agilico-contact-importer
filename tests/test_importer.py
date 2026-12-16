"""Unit and functional tests for Agilico Contact Importer core modules."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from csv_engine import CSVEngine
from normalizer import (
    classify_phone_number,
    clean_string,
    is_valid_phone_number,
    normalize_phone_number,
    sanitize_csv_cell,
)


class NormalizerTests(unittest.TestCase):
    def test_normalize_phone_number_uk_and_international(self):
        self.assertEqual(normalize_phone_number("7967179287.0"), "07967179287")
        self.assertEqual(normalize_phone_number("+44 (0) 7967 179287"), "07967179287")
        self.assertEqual(normalize_phone_number("00443302003200"), "03302003200")
        self.assertEqual(normalize_phone_number("+1 555 234 5678"), "+1 555 234 5678")
        self.assertEqual(normalize_phone_number("800123456"), "0800123456")

    def test_classify_and_validate_phone_number(self):
        self.assertEqual(classify_phone_number("07967179287"), "Mobile")
        self.assertEqual(classify_phone_number("+447967179287"), "Mobile")
        self.assertEqual(classify_phone_number("03302003200"), "Work")
        self.assertEqual(classify_phone_number("+15551234567"), "Work")

        self.assertTrue(is_valid_phone_number("07967179287"))
        self.assertTrue(is_valid_phone_number("204"))
        self.assertFalse(is_valid_phone_number("12"))
        self.assertFalse(is_valid_phone_number(""))

    def test_sanitize_csv_cell_prevents_formula_injection(self):
        self.assertEqual(sanitize_csv_cell("=CMD()"), "'=CMD()")
        self.assertEqual(sanitize_csv_cell("+123"), "'+123")
        self.assertEqual(sanitize_csv_cell("Normal Name"), "Normal Name")
        self.assertEqual(clean_string("12345.0"), "12345")


class CSVEngineTests(unittest.TestCase):
    def test_read_utf16_and_audit_contacts(self):
        csv_content = (
            "First Name,Last Name,Display Name,Mobile,Work Phone\n"
            "Alice,Smith,Alice Smith,7967179287,\n"
            "Alice,Smith,Alice Smith,7967179287,\n"
            "Bob,Jones,Bob Jones,,01234567890\n"
            "Alice,Smith,Alice Smith,12,\n"
            "Dana,White,Dana White,,\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "contacts_utf16.csv")
            with open(path, "w", encoding="utf-16") as f:
                f.write(csv_content)

            contacts, headers, candidates, mapping = CSVEngine.read_contacts_csv(path)
            self.assertEqual(len(contacts), 5)
            self.assertEqual(contacts[0]["number"], "07967179287")
            self.assertEqual(contacts[2]["number"], "01234567890")
            self.assertIn("Mobile", candidates)

            audit = CSVEngine.audit_contacts(contacts)
            self.assertEqual(audit["total"], 5)
            self.assertEqual(audit["unique_count"], 4)
            self.assertEqual(audit["exact_duplicate_count"], 1)
            self.assertEqual(audit["missing_number_rows"], [5])
            self.assertEqual(audit["invalid_number_rows"], [4])
            self.assertEqual(audit["duplicate_display_name_rows"], [4])

            skipped_path = CSVEngine.export_skipped_contacts(
                [{"row_num": 2, "first_name": "Alice", "last_name": "Smith", "display_name": "Alice Smith", "number": "07967179287"}],
                path,
            )
            self.assertIsNotNone(skipped_path)
            self.assertTrue(os.path.exists(skipped_path))

            summary_path = CSVEngine.export_import_summary({"added": 3, "skipped": 1, "failed": 0}, path)
            self.assertIsNotNone(summary_path)
            with open(summary_path, encoding="utf-8") as sf:
                data = json.load(sf)
            self.assertEqual(data["added"], 3)


if __name__ == "__main__":
    unittest.main()
