# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Flag fields that were never used

Title: Report fields with no last used date

Description: Add a `never-used` warning for active fields
that have no last used date at all, so a team can see
which fields were created and then never touched. A field
with a last used date, even an old one, does not count.
Inactive fields are skipped, because they are switched
off on purpose. The sample file has no such field, so
add one row to the sample CSV to cover it and update the
README counts.

Difficulty: Easy

Acceptance criteria: the new sample row produces a
`never-used` warning and no other new finding; the
clean file is unchanged; a test checks the warning and
the inactive exemption; README documents the check.

## 2. Add a field type filter

Title: Let teams audit one field type at a time

Description: Add a `--type` flag (text, dropdown, and so
on) that audits only the fields of that type, so a team
can clean up dropdowns without wading through text
fields. The summary counts, the per-field fill-rate
table, and the fill-rate summary then cover only that
type, duplicate title checks only compare fields inside
the filter, and too-many-required counts only the
required fields inside the filter. Rows with no type
(malformed rows, rows with no title) are dropped from
the report while the filter is active.

Difficulty: Easy

Acceptance criteria: with `--type dropdown` the sample
report covers 11 dropdowns with 10 findings, 8 errors,
and 2 warnings; with `--type text` it covers 18 text
fields with 17 findings, 10 errors, and 7 warnings; a
test covers the filter; README documents the flag.

## 3. Report the least filled active field in the summary

Title: Print the field with the lowest fill rate

Description: The fill-rate summary already names the
lowest fill, but only as a line inside the summary
section. Add the same fact to the one-line summary
counts, as `lowest fill: F-116 (Empty dropdown) at
0.0%`, so a support lead sees the worst case without
scrolling. When no active field has a known fill rate,
the extra part is omitted.

Difficulty: Easy

Acceptance criteria: the line appears for the sample
file naming F-116, Empty dropdown, at 0.0 percent; it
is absent for a file with no known fill rates; JSON
output is unchanged; a test checks both cases.

## 4. Export the dead field ids to a file

Title: Write the low-fill and no-form field ids to a file

Description: Add a `--dead-out` flag that writes the ids
of the low-fill fields and the fields that appear on no
ticket form (including a required field on no form),
one per line, to a file, so the list can go straight
into a Zendesk cleanup ticket. The text report is
unchanged. Form-level findings do not contribute ids.

Difficulty: Easy

Acceptance criteria: with `--dead-out dead.txt` the file
contains F-104, F-105, F-111, F-112, F-116, and F-128
for the sample file, one id per line in id order; the
file is empty for the clean file; a test checks the file
contents.
