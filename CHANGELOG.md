# Changelog

## 1.0.0 - 2026-12-04

Initial release.

* Zendesk ticket fields audit over a fields CSV
  export: fields filled on under 5 percent of sampled
  tickets, fields with no description, dropdown fields
  with overlapping or duplicate option labels or tags,
  fields required to solve on forms where the field
  never appears, fields on no ticket form at all, text
  fields carrying category data that should be a
  dropdown, duplicate field titles ignoring case and
  separators, and forms carrying more than 2
  required-to-solve fields.
* Options format: semicolon-separated entries in the
  options column, for example
  "Billing;Technical;Refund", with an optional tag
  after a colon, for example "Sales:sales". Option
  labels and tags are compared case-insensitively.
  Forms format: semicolon-separated ticket form names
  in the forms column, for example
  "Default ticket form;Billing form".
* Fill rate is tickets with a value divided by total
  tickets sampled, times 100. When either count is
  missing, when the total sampled is zero, or when
  more tickets carry a value than were sampled, the
  fill rate is unknown and shown as n/a; the last case
  is also a fill-count-exceeds-total error.
* Overlap means one option label is the other with
  extra words, for example "Billing" and "Billing
  issue". A shared prefix with no word boundary, such
  as "Billing" and "Billings", is not an overlap.
* A text field counts as carrying category data when
  its optional sample values column lists 2 to 10
  distinct short values, each 40 characters or fewer.
  One value is a constant, more than ten is an
  open-ended set, and a long value is prose, so none
  of those count. Textarea fields are not checked, and
  without a sample values column the check is skipped.
* A field required to solve on no form gets the
  required-not-on-form error, not the no-forms warning
  on top of it. The too-many-required check counts
  active required-to-solve fields per form, and emits
  one finding per form over the limit, naming the form
  and its required field ids. A field on two forms
  counts toward both.
* Data quality checks: duplicate field ids, malformed
  rows, empty field titles, invalid or future
  timestamps, invalid counts, option count mismatches,
  fill counts above the total sampled, invalid field
  types, and invalid flags.
* Inactive fields (active flag false) skip the
  low-fill, unknown-fill-rate, no-forms, and
  required-not-on-form checks, because they are
  switched off on purpose; every other check still
  applies to them.
* The average fill rate and the lowest fill cover
  active fields only, because an inactive field sitting
  at 0 percent is a choice, not a problem. Fields with
  an unknown fill rate are left out of both.
* Per-field fill-rate table ranked lowest first, with
  errors, warnings, and a risk score (10 per error, 3
  per warning; HIGH 20+, MEDIUM 6+), and a fill-rate
  summary with the average fill rate, the lowest fill,
  and the most filled field. Findings are attributed
  to fields by source line, so two rows sharing one
  field id are scored separately.
* Boundary rules are inclusive: a fill rate exactly at
  --min-fill passes, one below fails, and a form with
  exactly --max-required required-to-solve fields
  passes, one more fails.
* Defensive timestamp parsing (ISO 8601 with or without
  a timezone, plus common day/month/year forms); a bad
  row is reported as a finding and never crashes the
  run. UTF-8 BOM headers and extra columns handled.
  A CSV can be read from a file or from stdin with "-".
* Findings carry a field id, a check name, a severity
  (error or warning), and a message; errors and warnings
  are counted in the summary.
* Text and --json output, --out file output, --min-fill,
  --max-required, and --as-of thresholds, and a --check
  CI gate that exits 1 on errors (and on warnings with
  --strict).
* Zero dependencies, Python 3.9 or newer.
