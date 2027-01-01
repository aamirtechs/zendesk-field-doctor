"""Tests for zendesk_field_doctor."""

import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zendesk_field_doctor as zfd

AS_OF = datetime(2026, 12, 4, tzinfo=timezone.utc)

HEADER = ("field_id,field_title,field_type,active,required_to_solve,"
          "required_to_submit,visible_to_end_users,description,"
          "options,option_count,tickets_with_value,"
          "total_tickets_sampled,created_at,last_used_at,forms,"
          "sample_values")

COLUMNS = HEADER.split(",")

BASE = {
    "field_id": "F-1",
    "field_title": "Test field",
    "field_type": "text",
    "active": "true",
    "required_to_solve": "false",
    "required_to_submit": "false",
    "visible_to_end_users": "true",
    "description": "A test field",
    "options": "",
    "option_count": "0",
    "tickets_with_value": "500",
    "total_tickets_sampled": "1000",
    "created_at": "2026-01-10",
    "last_used_at": "2026-12-01",
    "forms": "Default ticket form",
    "sample_values": "",
}


def make_csv(rows):
    """Build CSV text from a list of row dicts."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(COLUMNS)
    for row in rows:
        writer.writerow([row.get(col, "") for col in COLUMNS])
    return output.getvalue()


def one_row(**overrides):
    """Return one row dict based on BASE with overrides applied."""
    row = dict(BASE)
    row.update(overrides)
    return row


def run_audit(rows, **kwargs):
    """Parse and audit rows, returning (fields, findings)."""
    fields, findings = zfd.parse_csv_text(make_csv(rows), AS_OF)
    findings.extend(zfd.audit(fields, AS_OF, **kwargs))
    return fields, findings


def check_names(findings):
    """Return the (field, check, severity) triples of findings."""
    return [(item.field, item.check, item.severity)
            for item in findings]


class TestParseTimestamp(unittest.TestCase):
    def test_iso_date(self):
        parsed = zfd.parse_timestamp("2026-12-01")
        self.assertEqual(parsed.day, 1)
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_iso_datetime_with_z(self):
        parsed = zfd.parse_timestamp("2026-12-01T09:30:00Z")
        self.assertEqual(parsed.hour, 9)
        self.assertEqual(parsed.minute, 30)

    def test_datetime_with_space(self):
        parsed = zfd.parse_timestamp("2026-12-01 09:30:00")
        self.assertEqual(parsed.hour, 9)

    def test_day_month_year(self):
        parsed = zfd.parse_timestamp("01/12/2026")
        self.assertEqual(parsed.day, 1)
        self.assertEqual(parsed.month, 12)

    def test_invalid_returns_none(self):
        self.assertIsNone(zfd.parse_timestamp("not-a-date"))
        self.assertIsNone(zfd.parse_timestamp("32/13/2026"))

    def test_empty_returns_none(self):
        self.assertIsNone(zfd.parse_timestamp(""))
        self.assertIsNone(zfd.parse_timestamp(None))


class TestParseCount(unittest.TestCase):
    def test_plain_number(self):
        self.assertEqual(zfd.parse_count("42"), (42, True))

    def test_thousands_comma(self):
        self.assertEqual(zfd.parse_count("1,000"), (1000, True))

    def test_zero(self):
        self.assertEqual(zfd.parse_count("0"), (0, True))

    def test_negative_is_invalid(self):
        self.assertEqual(zfd.parse_count("-5"), (None, False))

    def test_text_is_invalid(self):
        self.assertEqual(zfd.parse_count("many"), (None, False))

    def test_empty_is_missing(self):
        self.assertEqual(zfd.parse_count(""), (None, True))


class TestParseFlag(unittest.TestCase):
    def test_yes_is_true(self):
        self.assertEqual(zfd.parse_flag("YES", False), (True, True))

    def test_zero_is_false(self):
        self.assertEqual(zfd.parse_flag("0", True), (False, True))

    def test_inactive_is_false(self):
        self.assertEqual(zfd.parse_flag("inactive", True),
                         (False, True))

    def test_empty_returns_default(self):
        self.assertEqual(zfd.parse_flag("", True), (True, True))
        self.assertEqual(zfd.parse_flag("", False), (False, True))

    def test_maybe_is_invalid(self):
        self.assertEqual(zfd.parse_flag("maybe", True),
                         (True, False))


class TestNormalizeText(unittest.TestCase):
    def test_case_insensitive(self):
        self.assertEqual(zfd.normalize_text("Order Number"),
                         zfd.normalize_text("ORDER NUMBER"))

    def test_dash_is_separator(self):
        self.assertEqual(zfd.normalize_text("Order-number"),
                         "order number")

    def test_underscore_is_separator(self):
        self.assertEqual(zfd.normalize_text("Order_Number"),
                         "order number")

    def test_repeated_separators_collapse(self):
        self.assertEqual(zfd.normalize_text("Order  --  Number"),
                         "order number")


class TestParseOptions(unittest.TestCase):
    def test_plain_labels(self):
        self.assertEqual(
            zfd.parse_options("Billing;Technical;Refund"),
            [("Billing", None), ("Technical", None),
             ("Refund", None)])

    def test_label_and_tag(self):
        self.assertEqual(
            zfd.parse_options("Sales:sales;Support:support"),
            [("Sales", "sales"), ("Support", "support")])

    def test_empty(self):
        self.assertEqual(zfd.parse_options(""), [])
        self.assertEqual(zfd.parse_options(None), [])

    def test_empty_tag_is_none(self):
        self.assertEqual(zfd.parse_options("Sales:"),
                         [("Sales", None)])

    def test_whitespace_trimmed(self):
        self.assertEqual(
            zfd.parse_options(" Billing ; Technical "),
            [("Billing", None), ("Technical", None)])


class TestFillRate(unittest.TestCase):
    def make_field(self, with_value, total):
        return {"tickets_with_value": with_value,
                "total_tickets_sampled": total}

    def test_half(self):
        self.assertEqual(
            zfd.fill_rate(self.make_field(500, 1000)), 50.0)

    def test_zero_fill(self):
        self.assertEqual(
            zfd.fill_rate(self.make_field(0, 1000)), 0.0)

    def test_zero_total_is_unknown(self):
        self.assertIsNone(
            zfd.fill_rate(self.make_field(0, 0)))

    def test_missing_total_is_unknown(self):
        self.assertIsNone(
            zfd.fill_rate(self.make_field(10, None)))

    def test_missing_with_value_is_unknown(self):
        self.assertIsNone(
            zfd.fill_rate(self.make_field(None, 1000)))

    def test_with_value_above_total_is_unknown(self):
        self.assertIsNone(
            zfd.fill_rate(self.make_field(1200, 1000)))


class TestParseCsv(unittest.TestCase):
    def test_base_row_is_clean(self):
        fields, findings = run_audit([one_row()])
        self.assertEqual(len(fields), 1)
        self.assertEqual(findings, [])

    def test_bom_header_handled(self):
        text = "\ufeff" + make_csv([one_row()])
        fields, findings = zfd.parse_csv_text(text, AS_OF)
        self.assertEqual(len(fields), 1)
        self.assertEqual(findings, [])

    def test_missing_field_id_column_raises(self):
        text = "title,type\nTest field,text\n"
        with self.assertRaises(ValueError):
            zfd.parse_csv_text(text, AS_OF)

    def test_empty_file_raises(self):
        with self.assertRaises(ValueError):
            zfd.parse_csv_text("", AS_OF)

    def test_malformed_row_skipped_and_reported(self):
        text = HEADER + "\nF-1,Test field\n"
        fields, findings = zfd.parse_csv_text(text, AS_OF)
        self.assertEqual(fields, [])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "malformed-row")
        self.assertEqual(findings[0].severity, "error")

    def test_empty_title_skipped_and_reported(self):
        fields, findings = run_audit(
            [one_row(field_title="")])
        self.assertEqual(fields, [])
        self.assertEqual(
            check_names(findings),
            [("F-1", "empty-title", "error")])

    def test_duplicate_id_reported_but_audited(self):
        fields, findings = run_audit(
            [one_row(), one_row(field_title="Second field")])
        self.assertEqual(len(fields), 2)
        self.assertEqual(
            check_names(findings),
            [("F-1", "duplicate-field-id", "error")])

    def test_invalid_type_reported(self):
        fields, findings = run_audit(
            [one_row(field_type="workflow")])
        self.assertEqual(len(fields), 1)
        self.assertEqual(
            check_names(findings),
            [("F-1", "invalid-field-type", "error")])

    def test_invalid_active_flag_treated_as_active(self):
        fields, findings = run_audit(
            [one_row(active="maybe")])
        self.assertTrue(fields[0]["active"])
        self.assertEqual(
            check_names(findings),
            [("F-1", "invalid-flag", "error")])

    def test_invalid_required_flag_treated_as_false(self):
        fields, findings = run_audit(
            [one_row(required_to_solve="perhaps")])
        self.assertFalse(fields[0]["required_to_solve"])
        self.assertEqual(
            check_names(findings),
            [("F-1", "invalid-flag", "error")])

    def test_invalid_option_count_reported(self):
        fields, findings = run_audit(
            [one_row(option_count="many")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "invalid-count", "error")])

    def test_option_count_mismatch_reported(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="EMEA;APAC;AMER", option_count="5")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "option-count-mismatch", "error")])

    def test_fill_exceeds_total_reported(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="1200")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "fill-count-exceeds-total", "error")])

    def test_never_used_requires_an_active_field_and_blank_date(self):
        _, findings = run_audit([one_row(last_used_at="")])
        self.assertEqual(check_names(findings),
                         [("F-1", "never-used", "warning")])
        for row in (one_row(active="false", last_used_at=""),
                    one_row(last_used_at="2020-01-01"),
                    one_row(last_used_at="not-a-date")):
            with self.subTest(row=row):
                _, findings = run_audit([row])
                self.assertNotIn("never-used", [f.check for f in findings])

    def test_invalid_timestamp_reported_row_still_audited(self):
        fields, findings = run_audit(
            [one_row(created_at="not-a-date",
                     tickets_with_value="10")])
        self.assertEqual(len(fields), 1)
        self.assertIn(("F-1", "invalid-timestamp", "error"),
                      check_names(findings))
        self.assertIn(("F-1", "low-fill", "error"),
                      check_names(findings))

    def test_future_timestamp_reported(self):
        fields, findings = run_audit(
            [one_row(last_used_at="2026-12-10")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "future-timestamp", "error")])

    def test_header_aliases(self):
        text = ("id,name,kind\n"
                "F-9,Aliased field,text\n")
        fields, findings = zfd.parse_csv_text(text, AS_OF)
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0]["title"], "Aliased field")
        self.assertEqual(fields[0]["type"], "text")

    def test_extra_columns_ignored(self):
        text = HEADER + ",extra_column\n" + make_csv(
            [one_row()]).split("\n", 1)[1].rstrip("\n") + ",zzz\n"
        fields, findings = zfd.parse_csv_text(text, AS_OF)
        self.assertEqual(len(fields), 1)
        self.assertEqual(findings, [])

    def test_blank_lines_skipped(self):
        text = make_csv([one_row()]) + "\n\n"
        fields, findings = zfd.parse_csv_text(text, AS_OF)
        self.assertEqual(len(fields), 1)
        self.assertEqual(findings, [])


class TestLowFill(unittest.TestCase):
    def test_below_minimum_is_error(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="40")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "low-fill", "error")])
        self.assertIn("4.0%", findings[0].message)
        self.assertIn("40 of 1000", findings[0].message)

    def test_exactly_at_minimum_passes(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="50")])
        self.assertEqual(findings, [])

    def test_above_minimum_passes(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="51")])
        self.assertEqual(findings, [])

    def test_zero_fill_is_error(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="0")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "low-fill", "error")])

    def test_inactive_field_skips_low_fill(self):
        fields, findings = run_audit(
            [one_row(active="false", tickets_with_value="0",
                     forms="")])
        self.assertEqual(findings, [])

    def test_higher_min_fill_flags_more(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="90")], min_fill=10.0)
        self.assertEqual(
            check_names(findings),
            [("F-1", "low-fill", "error")])

    def test_lower_min_fill_passes(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="40")], min_fill=1.0)
        self.assertEqual(findings, [])

    def test_unknown_fill_rate_is_warning(self):
        fields, findings = run_audit(
            [one_row(total_tickets_sampled="")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "unknown-fill-rate", "warning")])

    def test_zero_total_is_unknown_not_low_fill(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="0",
                     total_tickets_sampled="0")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "unknown-fill-rate", "warning")])


class TestDescriptionAndForms(unittest.TestCase):
    def test_no_description_is_warning(self):
        fields, findings = run_audit([one_row(description="")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "no-description", "warning")])

    def test_no_forms_is_warning(self):
        fields, findings = run_audit([one_row(forms="")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "no-forms", "warning")])

    def test_required_not_on_form_is_error(self):
        fields, findings = run_audit(
            [one_row(required_to_solve="true", forms="")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "required-not-on-form", "error")])

    def test_required_on_form_passes(self):
        fields, findings = run_audit(
            [one_row(required_to_solve="true")])
        self.assertEqual(findings, [])

    def test_inactive_required_not_on_form_skipped(self):
        fields, findings = run_audit(
            [one_row(active="false", required_to_solve="true",
                     forms="")])
        self.assertEqual(findings, [])

    def test_inactive_no_forms_skipped(self):
        fields, findings = run_audit(
            [one_row(active="false", forms="")])
        self.assertEqual(findings, [])


class TestDuplicateTitle(unittest.TestCase):
    def test_case_variant_is_duplicate(self):
        fields, findings = run_audit(
            [one_row(field_id="F-1", field_title="Order number"),
             one_row(field_id="F-2", field_title="ORDER NUMBER")])
        self.assertEqual(
            check_names(findings),
            [("F-2", "duplicate-title", "error")])

    def test_separator_variant_is_duplicate(self):
        fields, findings = run_audit(
            [one_row(field_id="F-1", field_title="Order number"),
             one_row(field_id="F-2", field_title="Order-number")])
        self.assertEqual(
            check_names(findings),
            [("F-2", "duplicate-title", "error")])

    def test_distinct_titles_pass(self):
        fields, findings = run_audit(
            [one_row(field_id="F-1", field_title="Order number"),
             one_row(field_id="F-2", field_title="Invoice number")])
        self.assertEqual(findings, [])

    def test_third_duplicate_also_flagged(self):
        fields, findings = run_audit(
            [one_row(field_id="F-1", field_title="Order number"),
             one_row(field_id="F-2", field_title="ORDER NUMBER"),
             one_row(field_id="F-3", field_title="Order_Number")])
        self.assertEqual(
            check_names(findings),
            [("F-2", "duplicate-title", "error"),
             ("F-3", "duplicate-title", "error")])


class TestOptions(unittest.TestCase):
    def test_duplicate_labels_are_error(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="Damaged;Wrong item;Damaged",
                     option_count="3")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "duplicate-options", "error")])
        self.assertIn("damaged", findings[0].message)

    def test_duplicate_labels_case_insensitive(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="Damaged;damaged",
                     option_count="2")])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].check, "duplicate-options")

    def test_duplicate_tags_are_error(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="Sales:sales;Support:support;"
                             "Billing:sales",
                     option_count="3")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "duplicate-options", "error")])
        self.assertIn("sales", findings[0].message)

    def test_duplicate_tags_case_insensitive(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="Sales:Sales;Support:SALES",
                     option_count="2")])
        self.assertEqual(len(findings), 1)

    def test_overlapping_labels_are_warning(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="Billing;Billing issue;Technical",
                     option_count="3")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "overlapping-options", "warning")])

    def test_prefix_without_word_boundary_is_not_overlap(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="Billing;Billings",
                     option_count="2")])
        self.assertEqual(findings, [])

    def test_distinct_labels_pass(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="Low;Medium;High",
                     option_count="3")])
        self.assertEqual(findings, [])

    def test_dropdown_with_no_options_is_error(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown", options="",
                     option_count="0")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "dropdown-no-options", "error")])

    def test_multiselect_with_options_passes(self):
        fields, findings = run_audit(
            [one_row(field_type="multiselect",
                     options="A;B;C", option_count="3")])
        self.assertEqual(findings, [])

    def test_options_on_text_is_warning(self):
        fields, findings = run_audit(
            [one_row(options="A;B", option_count="2")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "options-on-non-dropdown", "warning")])

    def test_options_on_checkbox_is_warning(self):
        fields, findings = run_audit(
            [one_row(field_type="checkbox",
                     options="A;B", option_count="2")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "options-on-non-dropdown", "warning")])

    def test_three_related_labels_give_three_warnings(self):
        fields, findings = run_audit(
            [one_row(field_type="dropdown",
                     options="Billing;Billing issue;"
                             "Billing issue escalated",
                     option_count="3")])
        self.assertEqual(len(findings), 3)
        self.assertTrue(all(item.check == "overlapping-options"
                            for item in findings))


class TestCategoryData(unittest.TestCase):
    def test_four_values_is_warning(self):
        fields, findings = run_audit(
            [one_row(sample_values="Email;Phone;Chat;WhatsApp")])
        self.assertEqual(
            check_names(findings),
            [("F-1", "text-field-category-data", "warning")])

    def test_two_values_is_warning(self):
        fields, findings = run_audit(
            [one_row(sample_values="Email;Phone")])
        self.assertEqual(len(findings), 1)

    def test_ten_values_is_warning(self):
        values = ";".join("Value%d" % number
                          for number in range(10))
        fields, findings = run_audit(
            [one_row(sample_values=values)])
        self.assertEqual(len(findings), 1)

    def test_one_value_is_not_category(self):
        fields, findings = run_audit(
            [one_row(sample_values="Email")])
        self.assertEqual(findings, [])

    def test_eleven_values_is_not_category(self):
        values = ";".join("Value%d" % number
                          for number in range(11))
        fields, findings = run_audit(
            [one_row(sample_values=values)])
        self.assertEqual(findings, [])

    def test_long_value_is_not_category(self):
        fields, findings = run_audit(
            [one_row(sample_values="Email;Phone;"
                     "A very long free text value that keeps "
                     "going past forty characters")])
        self.assertEqual(findings, [])

    def test_textarea_is_not_flagged(self):
        fields, findings = run_audit(
            [one_row(field_type="textarea",
                     sample_values="Email;Phone;Chat")])
        self.assertEqual(findings, [])

    def test_no_sample_values_skips_check(self):
        fields, findings = run_audit([one_row()])
        self.assertEqual(findings, [])

    def test_case_insensitive_distinct_count(self):
        fields, findings = run_audit(
            [one_row(sample_values="Email;email;Phone")])
        self.assertEqual(len(findings), 1)


class TestTooManyRequired(unittest.TestCase):
    def make_required(self, field_id, form):
        return one_row(field_id=field_id,
                       field_title="Field " + field_id,
                       required_to_solve="true", forms=form)

    def test_exactly_two_required_passes(self):
        fields, findings = run_audit(
            [self.make_required("F-1", "Default ticket form"),
             self.make_required("F-2", "Default ticket form")])
        self.assertEqual(findings, [])

    def test_three_required_is_error(self):
        fields, findings = run_audit(
            [self.make_required("F-1", "Default ticket form"),
             self.make_required("F-2", "Default ticket form"),
             self.make_required("F-3", "Default ticket form")])
        self.assertEqual(
            check_names(findings),
            [("form:Default ticket form", "too-many-required",
              "error")])
        self.assertIn("3 required-to-solve", findings[0].message)

    def test_inactive_required_not_counted(self):
        rows = [self.make_required("F-1", "Default ticket form"),
                self.make_required("F-2", "Default ticket form"),
                one_row(field_id="F-3", field_title="Field F-3",
                        active="false", required_to_solve="true",
                        forms="Default ticket form")]
        fields, findings = run_audit(rows)
        self.assertEqual(findings, [])

    def test_required_counted_per_form(self):
        fields, findings = run_audit(
            [self.make_required("F-1", "Form A"),
             self.make_required("F-2", "Form A"),
             self.make_required("F-3", "Form B")])
        self.assertEqual(findings, [])

    def test_max_required_three_passes_with_three(self):
        fields, findings = run_audit(
            [self.make_required("F-1", "Default ticket form"),
             self.make_required("F-2", "Default ticket form"),
             self.make_required("F-3", "Default ticket form")],
            max_required=3)
        self.assertEqual(findings, [])

    def test_max_required_one_fails_with_two(self):
        fields, findings = run_audit(
            [self.make_required("F-1", "Default ticket form"),
             self.make_required("F-2", "Default ticket form")],
            max_required=1)
        self.assertEqual(len(findings), 1)


class TestSummarize(unittest.TestCase):
    def test_counts(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="40"),
             one_row(field_id="F-2", field_title="Second",
                     description="")])
        summary = zfd.summarize(fields, findings, AS_OF)
        self.assertEqual(summary["fields"], 2)
        self.assertEqual(summary["findings"], 2)
        self.assertEqual(summary["errors"], 1)
        self.assertEqual(summary["warnings"], 1)
        self.assertEqual(summary["low_fill"], 1)
        self.assertEqual(summary["no_description"], 1)

    def test_per_field_table_lowest_first(self):
        fields, findings = run_audit(
            [one_row(field_id="F-1", tickets_with_value="900"),
             one_row(field_id="F-2", field_title="Second",
                     tickets_with_value="100"),
             one_row(field_id="F-3", field_title="Third",
                     total_tickets_sampled="")])
        summary = zfd.summarize(fields, findings, AS_OF)
        order = [entry["field"] for entry in summary["per_field"]]
        self.assertEqual(order, ["F-2", "F-1", "F-3"])

    def test_average_and_lowest_exclude_inactive(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="500"),
             one_row(field_id="F-2", field_title="Inactive",
                     active="false", tickets_with_value="0",
                     forms="")])
        summary = zfd.summarize(fields, findings, AS_OF)
        self.assertEqual(summary["average_fill"], 50.0)
        self.assertEqual(summary["lowest_fill"]["field"], "F-1")

    def test_most_filled(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="500"),
             one_row(field_id="F-2", field_title="Second",
                     tickets_with_value="950")])
        summary = zfd.summarize(fields, findings, AS_OF)
        self.assertEqual(summary["most_filled"]["field"], "F-2")

    def test_risk_levels(self):
        self.assertEqual(zfd.risk_level(20), "HIGH")
        self.assertEqual(zfd.risk_level(19), "MEDIUM")
        self.assertEqual(zfd.risk_level(6), "MEDIUM")
        self.assertEqual(zfd.risk_level(5), "LOW")
        self.assertEqual(zfd.risk_level(0), "LOW")


class TestRender(unittest.TestCase):
    def test_text_clean_message(self):
        fields, findings = run_audit([one_row()])
        summary = zfd.summarize(fields, findings, AS_OF)
        text = zfd.render_text(fields, findings, summary)
        self.assertIn("All fields clean.", text)
        self.assertIn("Fields: 1", text)

    def test_json_output(self):
        fields, findings = run_audit(
            [one_row(tickets_with_value="40")])
        summary = zfd.summarize(fields, findings, AS_OF)
        report = json.loads(
            zfd.render_json(fields, findings, summary))
        self.assertEqual(report["fields"], 1)
        self.assertEqual(report["errors"], 1)
        self.assertEqual(len(report["findings"]), 1)
        self.assertEqual(len(report["per_field"]), 1)


class TestMain(unittest.TestCase):
    def setUp(self):
        self.base = os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))
        self.examples = os.path.join(self.base, "examples")

    def run_main(self, args):
        output = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = output
        try:
            code = zfd.main(args)
        finally:
            sys.stdout = old_stdout
        return code, output.getvalue()

    def test_sample_check_exits_one(self):
        code, _text = self.run_main(
            [os.path.join(self.examples, "sample.csv"),
             "--as-of", "2026-12-04", "--check"])
        self.assertEqual(code, 1)

    def test_clean_check_exits_zero(self):
        code, _text = self.run_main(
            [os.path.join(self.examples, "clean.csv"), "--check"])
        self.assertEqual(code, 0)

    def test_warnings_only_check_exits_zero(self):
        code, _text = self.run_main(
            [os.path.join(self.examples, "warnings-only.csv"),
             "--check"])
        self.assertEqual(code, 0)

    def test_warnings_only_strict_exits_one(self):
        code, _text = self.run_main(
            [os.path.join(self.examples, "warnings-only.csv"),
             "--check", "--strict"])
        self.assertEqual(code, 1)

    def test_json_output_is_valid(self):
        code, text = self.run_main(
            [os.path.join(self.examples, "sample.csv"),
             "--as-of", "2026-12-04", "--json"])
        self.assertEqual(code, 0)
        report = json.loads(text)
        self.assertEqual(report["fields"], 33)
        self.assertEqual(len(report["findings"]), 34)
        self.assertEqual(report["errors"], 23)

    def test_out_writes_file(self):
        with tempfile.TemporaryDirectory() as directory:
            out_path = os.path.join(directory, "report.txt")
            code, _text = self.run_main(
                [os.path.join(self.examples, "clean.csv"),
                 "--out", out_path])
            self.assertEqual(code, 0)
            with open(out_path, encoding="utf-8") as handle:
                self.assertIn("All fields clean.",
                              handle.read())

    def test_dead_out_preserves_report_and_replaces_old_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "dead.txt")
            sample = [os.path.join(self.examples, "sample.csv"),
                      "--as-of", "2026-12-04", "--check"]
            expected = self.run_main(sample)
            result = self.run_main(sample + ["--dead-out", path])
            self.assertEqual(result, expected)
            self.assertEqual(result[0], 1)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(),
                                 "F-104\nF-105\nF-111\n"
                                 "F-112\nF-116\nF-128\n")

            code, _text = self.run_main(
                [os.path.join(self.examples, "clean.csv"),
                 "--dead-out", path])
            self.assertEqual(code, 0)
            self.assertEqual(os.path.getsize(path), 0)

    def test_dead_out_respects_min_fill_alongside_json_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "dead.txt")
            report = os.path.join(directory, "report.json")
            args = [os.path.join(self.examples, "sample.csv"),
                    "--as-of", "2026-12-04", "--min-fill", "0",
                    "--json"]
            _, expected = self.run_main(args)
            self.assertEqual(self.run_main(
                args + ["--dead-out", path, "--out", report]), (0, ""))
            with open(report, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), expected)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "F-104\nF-112\n")

    def test_dead_ids_are_sorted_unique_and_omit_row_labels(self):
        fields, findings = run_audit([
            one_row(field_id="F-9", forms=""),
            one_row(field_id="", forms=""),
            one_row(field_id="F-2", tickets_with_value="0"),
            one_row(field_id="F-9", tickets_with_value="0"),
            one_row(field_id="F-1", active="false", forms=""),
        ])
        self.assertEqual(zfd.render_dead_ids(fields, findings),
                         "F-2\nF-9\n")

    def test_dead_ids_reject_a_multiline_field_id(self):
        fields, findings = run_audit([
            one_row(field_id="F-1\nF-2", forms="")])
        with self.assertRaisesRegex(ValueError, "line break"):
            zfd.render_dead_ids(fields, findings)

    def test_dead_out_rejects_conflicting_or_unwritable_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            source = os.path.join(directory, "input.csv")
            report = os.path.join(directory, "report.txt")
            original = make_csv([one_row(forms="")])
            with open(source, "w", encoding="utf-8") as handle:
                handle.write(original)
            for path in (source, report, directory):
                with self.subTest(path=path):
                    code, _text = self.run_main(
                        [source, "--dead-out", path, "--out", report])
                    self.assertEqual(code, 2)
                    self.assertFalse(os.path.exists(report))
            with open(source, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), original)

    def test_missing_file_exits_two(self):
        code, _text = self.run_main(["no-such-file.csv"])
        self.assertEqual(code, 2)

    def test_bad_as_of_exits_two(self):
        code, _text = self.run_main(
            [os.path.join(self.examples, "clean.csv"),
             "--as-of", "not-a-date"])
        self.assertEqual(code, 2)

    def test_min_fill_out_of_range_exits_two(self):
        code, _text = self.run_main(
            [os.path.join(self.examples, "clean.csv"),
             "--min-fill", "101"])
        self.assertEqual(code, 2)

    def test_negative_max_required_exits_two(self):
        code, _text = self.run_main(
            [os.path.join(self.examples, "clean.csv"),
             "--max-required", "-1"])
        self.assertEqual(code, 2)

    def test_stdin_dash(self):
        module = os.path.join(self.base,
                              "zendesk_field_doctor.py")
        result = subprocess.run(
            [sys.executable, module, "-", "--as-of",
             "2026-12-04"],
            input=make_csv([one_row()]),
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("All fields clean.", result.stdout)


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.base = os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))
        self.examples = os.path.join(self.base, "examples")

    def load(self, name):
        path = os.path.join(self.examples, name)
        return zfd.parse_csv(path, AS_OF)

    def test_sample_counts(self):
        fields, findings = self.load("sample.csv")
        findings.extend(zfd.audit(fields, AS_OF))
        summary = zfd.summarize(fields, findings, AS_OF)
        self.assertEqual([item.check for item in findings if item.field == "F-135"],
                         ["never-used"])
        self.assertEqual(summary["fields"], 33)
        self.assertEqual(summary["findings"], 34)
        self.assertEqual(summary["errors"], 23)
        self.assertEqual(summary["warnings"], 11)
        self.assertEqual(summary["low_fill"], 5)
        self.assertEqual(summary["no_description"], 3)
        self.assertEqual(summary["duplicate_options"], 2)
        self.assertEqual(summary["overlapping_options"], 1)
        self.assertEqual(summary["duplicate_titles"], 2)
        self.assertEqual(summary["no_forms"], 1)
        self.assertEqual(summary["required_not_on_form"], 1)
        self.assertEqual(summary["text_category"], 1)
        self.assertEqual(summary["forms_over_required"], 2)

    def test_sample_headline_cases(self):
        fields, findings = self.load("sample.csv")
        findings.extend(zfd.audit(fields, AS_OF))
        names = check_names(findings)
        self.assertIn(("F-104", "low-fill", "error"), names)
        self.assertIn(("F-112", "required-not-on-form", "error"),
                      names)
        self.assertIn(("form:Default ticket form",
                       "too-many-required", "error"), names)
        self.assertIn(("form:Billing form",
                       "too-many-required", "error"), names)
        self.assertNotIn(("F-127", "low-fill", "error"), names)
        self.assertIn(("F-128", "low-fill", "error"), names)

    def test_sample_inactive_field_has_no_findings(self):
        fields, findings = self.load("sample.csv")
        findings.extend(zfd.audit(fields, AS_OF))
        self.assertEqual(
            [item for item in findings if item.field == "F-110"],
            [])

    def test_clean_has_no_findings(self):
        fields, findings = self.load("clean.csv")
        findings.extend(zfd.audit(fields, AS_OF))
        self.assertEqual(findings, [])

    def test_clean_passes_at_default_now(self):
        path = os.path.join(self.examples, "clean.csv")
        fields, findings = zfd.parse_csv(
            path, datetime.now(timezone.utc))
        findings.extend(zfd.audit(
            fields, datetime.now(timezone.utc)))
        self.assertEqual(findings, [])

    def test_warnings_only_counts(self):
        fields, findings = self.load("warnings-only.csv")
        findings.extend(zfd.audit(fields, AS_OF))
        summary = zfd.summarize(fields, findings, AS_OF)
        self.assertEqual(summary["findings"], 3)
        self.assertEqual(summary["errors"], 0)
        self.assertEqual(summary["warnings"], 3)


if __name__ == "__main__":
    unittest.main()
