# zendesk-field-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/zendesk-field-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/zendesk-field-doctor/issues)

A zero-dependency Python CLI that audits a Zendesk
ticket fields CSV export for the field rot that quietly
breaks support data: fields filled on under 5 percent
of sampled tickets, fields with no description, dropdown
fields with overlapping or duplicate option labels or
tags, fields required to solve on forms where the field
never appears, fields on no ticket form at all, text
fields carrying category data that should be a dropdown,
duplicate field titles ignoring case and separators, and
forms carrying more than 2 required-to-solve fields,
plus bad data such as malformed rows, invalid dates and
counts, and duplicate field ids.

Zendesk says more than 80,000 companies use it, and
BuiltWith counts 284,793 live websites running Zendesk,
so the audience is large. Adding a ticket field takes
seconds and nobody removes one, so fields accumulate:
audit guides say to review them once a year, deactivate
anything filled on under about 5 percent of tickets,
keep to 10 to 15 well-chosen fields rather than 30
mediocre ones, and keep required-to-solve fields to 2,
because beyond that agents pick whatever is first in
the list and data quality falls. Zendesk has no field
usage report, so the documented method is a manual
ticket export followed by counting fill rates by hand,
and config hygiene lives in paid tools such as Salto
and Configly, so no free offline CLI audits a fields
export for dead, duplicate, misconfigured, and
over-required fields.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install zendesk-field-doctor
```

Or run it straight from the source checkout:

```bash
python3 zendesk_field_doctor.py examples/sample.csv --as-of 2026-12-04
```

## Input format

A CSV export with a header row, one row per field.
Columns used: `field_id` (or `field`, `id`),
`field_title`, `field_type`, `active`,
`required_to_solve`, `required_to_submit`,
`visible_to_end_users`, `description`, `options`,
`option_count`, `tickets_with_value`,
`total_tickets_sampled`, `created_at`, `last_used_at`,
`forms`, and the optional `sample_values`. Extra columns
are ignored, so a full fields export works as-is. A
UTF-8 BOM header is handled. Only `field_id` is
required; the other columns are optional, and the checks
that need a missing column are skipped.

`field_title` also accepts `title` or `name`;
`field_type` also accepts `type` or `kind`; `active`
also accepts `is_active` or `enabled`;
`required_to_solve` also accepts `required_on_solve`
or `solve_required`; `required_to_submit` also accepts
`required_on_submit` or `submit_required`;
`visible_to_end_users` also accepts
`visible_to_end_user` or `visible`; `description`
also accepts `desc`; `options` also accepts
`option_labels`; `option_count` also accepts
`options_count` or `option_total`;
`tickets_with_value` also accepts `filled_tickets`
or `tickets_filled`; `total_tickets_sampled` also
accepts `total_sampled`, `sampled_tickets`, or
`total_tickets`; `created_at` also accepts `created`
or `created_date`; `last_used_at` also accepts
`last_used` or `last_used_date`; `forms` also accepts
`ticket_forms` or `form`; `sample_values` also accepts
`values` or `distinct_values`.

The flags accept true, false, yes, no, 1, 0, active,
and inactive (case-insensitive). An empty active flag
defaults to active, empty required flags default to
not required, and an empty visible flag defaults to
visible. `field_type` must be one of text, textarea,
checkbox, date, integer, decimal, dropdown, multiselect,
regexp, or tagger.

The `options` column holds semicolon-separated entries,
for example:

```
Billing;Technical;Refund
```

An entry may carry a tag after a colon, for example
`Sales:sales`, where the part before the colon is the
label the agent sees and the part after it is the tag
stored on the ticket. Option labels and tags are compared
case-insensitively.

The `forms` column holds semicolon-separated ticket
form names, for example:

```
Default ticket form;Billing form
```

A field with an empty forms column appears on no ticket
form.

The optional `sample_values` column holds
semicolon-separated distinct values seen on tickets,
for example `Email;Phone;Chat`. It powers the
text-field category check only; without it that check
is skipped.

Dates accept ISO 8601 with or without a timezone
(`2026-12-01`, `2026-12-01T09:30:00Z`), plus
day/month/year and month/day/year forms. A date with no
timezone is read as UTC. Counts accept whole numbers
with optional thousands commas.

## What it checks

Errors, the ones that mean a dead, duplicated,
misconfigured, or badly recorded field:

* `low-fill`: the field is filled on less than
  `--min-fill` (default 5) percent of sampled tickets.
  Inactive fields skip this check, because they are
  switched off on purpose.
* `required-not-on-form`: the field is required to
  solve but appears on no ticket form, so no ticket can
  ever be solved. Inactive fields skip this check.
* `too-many-required`: a ticket form carries more than
  `--max-required` (default 2) required-to-solve fields.
  One finding per form, listing the required field ids.
  Only active required fields are counted.
* `duplicate-title`: the title duplicates another
  field once case and separators are ignored, so agents
  see two fields with the same name.
* `duplicate-options`: two options share the same label
  or the same tag (case-insensitive), so agents see the
  same choice twice or two choices store the same tag.
* `dropdown-no-options`: a dropdown, multiselect, or
  tagger field has no options, so agents have nothing
  to pick from.
* `duplicate-field-id`: the same field id twice in the
  export, so the field was exported twice.
* `malformed-row`: a row with the wrong number of fields.
  The row is skipped and reported, never a crash.
* `empty-title`: a row with no field title. The row is
  skipped and reported.
* `invalid-timestamp`: a created or last used date that
  matches no known format. The row is still audited on
  the fields that did parse.
* `future-timestamp`: a created or last used date after
  `--as-of` (default now).
* `invalid-count`: an option count, tickets with a value,
  or total tickets sampled that is not a valid
  non-negative whole number.
* `option-count-mismatch`: the option count disagrees
  with the number of options listed, so the export
  disagrees with itself.
* `fill-count-exceeds-total`: tickets with a value is
  higher than total tickets sampled, so the counts
  cannot both be right.
* `invalid-field-type`: a field type that is not one of
  the known Zendesk types. The type checks are skipped
  for that field.
* `invalid-flag`: an active, required-to-solve,
  required-to-submit, or visible flag that is not true,
  false, yes, no, 1, 0, active, or inactive. The field
  is treated as the flag default.

Warnings, patterns worth investigating:

* `never-used`: an active field has a blank `last_used_at` cell.
  An old date still counts as use. A missing column does not
  establish that a field was never used.
* `unknown-fill-rate`: the fill rate cannot be computed
  because tickets with a value or total tickets sampled
  is missing or zero. Inactive fields skip this warning
  as well, because they are switched off on purpose.
* `no-description`: the field has no description, so
  agents cannot tell what it is for.
* `no-forms`: the field appears on no ticket form, so
  no agent ever sees it. A required-to-solve field on
  no form gets the stronger required-not-on-form error
  instead. Inactive fields skip this check.
* `overlapping-options`: one option label is the other
  with extra words, for example `Billing` and
  `Billing issue`, so agents cannot tell them apart.
* `text-field-category-data`: a text field carries 2 to
  10 distinct short values (each 40 characters or
  fewer), which is category data that should be a
  dropdown.
* `options-on-non-dropdown`: a field that is not a
  dropdown, multiselect, or tagger lists options, which
  Zendesk ignores for that type.

The summary reports total fields, active and inactive
counts, dropdown and text field counts, total findings,
errors, and warnings, with per-check counts, a per-field
fill-rate table ranked lowest first (score 10 per error,
3 per warning; HIGH 20+, MEDIUM 6+), and a fill-rate
summary with the average fill rate, the lowest fill, and
the most filled field. The `Fields:` line also names the
active field with the lowest known fill rate, if any.

## Usage

```bash
python3 zendesk_field_doctor.py examples/sample.csv --as-of 2026-12-04
```

Captured output:

```
ERROR [option-count-mismatch] F-115: option_count is 5 but 3 options are listed, so the export disagrees with itself
ERROR [invalid-count] F-117: tickets_with_value 'many' is not a valid non-negative whole number
ERROR [invalid-timestamp] F-118: created_at 'not-a-date' is not a readable date
ERROR [future-timestamp] F-119: last_used_at 2026-12-10 00:00 is after the as-of date 2026-12-04 00:00
ERROR [malformed-row] row 21: row has 2 fields but the header has 16, so the row was skipped
ERROR [empty-title] F-121: row has no field title, so the row was skipped
ERROR [duplicate-field-id] F-101: field id appears more than once in the export, so the field was exported twice
ERROR [invalid-field-type] F-123: field type 'workflow' is not one of text, textarea, checkbox, date, integer, decimal, dropdown, multiselect, regexp, tagger, so the type checks were skipped
ERROR [invalid-flag] F-124: active flag 'maybe' is not true, false, yes, no, 1, 0, active, or inactive, so the field was treated as active
ERROR [fill-count-exceeds-total] F-134: tickets_with_value is 1200 but only 1000 tickets were sampled, so the counts cannot both be right
WARNING [never-used] F-135: active field has no last used date
WARNING [overlapping-options] F-102: option labels 'billing' and 'billing issue' overlap, one is the other with extra words, so agents cannot tell them apart
ERROR [low-fill] F-104: field is filled on 1.2% of sampled tickets (12 of 1000), below the minimum of 5.0%
WARNING [no-description] F-104: field has no description, so agents cannot tell what it is for
WARNING [no-forms] F-104: field appears on no ticket form, so no agent ever sees it
ERROR [low-fill] F-105: field is filled on 4.0% of sampled tickets (40 of 1000), below the minimum of 5.0%
ERROR [duplicate-options] F-105: option label 'damaged' appears 2 times, so agents see the same choice twice
ERROR [duplicate-title] F-107: title 'ORDER NUMBER' duplicates field F-101 once case and separators are ignored, so agents see two fields with the same name
WARNING [text-field-category-data] F-108: text field carries 4 distinct short values (Email, Phone, Chat, WhatsApp), which is category data that should be a dropdown
WARNING [no-description] F-109: field has no description, so agents cannot tell what it is for
ERROR [low-fill] F-111: field is filled on 2.5% of sampled tickets (25 of 1000), below the minimum of 5.0%
ERROR [required-not-on-form] F-112: field is required to solve but appears on no ticket form, so no ticket can ever be solved
ERROR [duplicate-options] F-113: option tag 'sales' appears 2 times, so two choices store the same tag
ERROR [low-fill] F-116: field is filled on 0.0% of sampled tickets (0 of 1000), below the minimum of 5.0%
ERROR [dropdown-no-options] F-116: dropdown field has no options, so agents have nothing to pick from
WARNING [unknown-fill-rate] F-117: fill rate cannot be computed because tickets_with_value or total_tickets_sampled is missing or zero
WARNING [options-on-non-dropdown] F-125: field of type 'text' lists 2 options, but only dropdown, multiselect, and tagger fields use options
WARNING [no-description] F-126: field has no description, so agents cannot tell what it is for
ERROR [low-fill] F-128: field is filled on 4.9% of sampled tickets (49 of 1000), below the minimum of 5.0%
WARNING [unknown-fill-rate] F-129: fill rate cannot be computed because tickets_with_value or total_tickets_sampled is missing or zero
WARNING [unknown-fill-rate] F-130: fill rate cannot be computed because tickets_with_value or total_tickets_sampled is missing or zero
ERROR [duplicate-title] F-131: title 'Order-number' duplicates field F-101 once case and separators are ignored, so agents see two fields with the same name
ERROR [too-many-required] form:Billing form: form 'Billing form' carries 3 required-to-solve fields (F-102, F-132, F-133), more than the maximum of 2, so agents pick whatever is first in the list and data quality falls
ERROR [too-many-required] form:Default ticket form: form 'Default ticket form' carries 3 required-to-solve fields (F-102, F-105, F-106), more than the maximum of 2, so agents pick whatever is first in the list and data quality falls

Fields: 33, active: 32, inactive: 1, dropdowns: 11, text fields: 20, findings: 34, errors: 23, warnings: 11, lowest fill: F-116 (Empty dropdown) at 0.0%
Low fill: 5, no description: 3, duplicate options: 2, overlapping options: 1, duplicate titles: 2, no forms: 1, required not on form: 1, text category data: 1, forms over required limit: 2

Per-field fill-rate table (lowest first):
field    title                    type           fill   with  total errors warnings score risk
F-110    Old ticket source        dropdown       0.0%      0   1000      0        0     0 LOW
F-116    Empty dropdown           dropdown       0.0%      0   1000      2        0    20 HIGH
F-104    Legacy region code       text           1.2%     12   1000      1        2    16 MEDIUM
F-111    VIP status               checkbox       2.5%     25   1000      1        0    10 MEDIUM
F-105    Refund reason            dropdown       4.0%     40   1000      2        0    20 HIGH
F-128    Boundary fill below      text           4.9%     49   1000      1        0    10 MEDIUM
F-127    Boundary fill            text           5.0%     50   1000      0        0     0 LOW
F-106    Escalation level         dropdown       5.5%     55   1000      0        0     0 LOW
F-118    Bad date field           text          10.0%    100   1000      1        0    10 MEDIUM
F-119    Future field             text          10.0%    100   1000      1        0    10 MEDIUM
F-123    Mystery field            workflow      10.0%    100   1000      1        0    10 MEDIUM
F-124    Maybe active             text          10.0%    100   1000      1        0    10 MEDIUM
F-125    Options on text          text          10.0%    100   1000      0        1     3 LOW
F-135    Pickup reference         text          10.0%      1     10      0        1     3 LOW
F-115    Agent region             dropdown      15.0%    150   1000      1        0    10 MEDIUM
F-114    Product line             text          20.0%    200   1000      0        0     0 LOW
F-133    Payment method           dropdown      25.0%    250   1000      0        0     0 LOW
F-113    Department               dropdown      30.0%    300   1000      1        0    10 MEDIUM
F-132    Invoice number           text          30.0%    300   1000      0        0     0 LOW
F-108    Preferred contact channe text          40.0%    400   1000      0        1     3 LOW
F-112    Required but orphaned    dropdown      50.0%    500   1000      1        0    10 MEDIUM
F-107    ORDER NUMBER             text          60.0%    600   1000      1        0    10 MEDIUM
F-126    Shipping method          dropdown      62.0%    620   1000      0        1     3 LOW
F-103    Priority level           dropdown      69.0%    690   1000      0        0     0 LOW
F-131    Order-number             text          70.0%    700   1000      1        0    10 MEDIUM
F-102    Issue category           dropdown      72.0%    720   1000      0        1     3 LOW
F-101    Second copy of F-101     text          80.0%    800   1000      1        0    10 MEDIUM
F-101    Order number             text          85.0%    850   1000      0        0     0 LOW
F-109    Internal notes           textarea      95.0%    950   1000      0        1     3 LOW
F-117    Bad count field          text            n/a      -   1000      1        1    13 MEDIUM
F-129    Unknown fill             text            n/a     10      -      0        1     3 LOW
F-130    Zero total               text            n/a      0      0      0        1     3 LOW
F-134    More filled than sampled text            n/a   1200   1000      1        0    10 MEDIUM

Fill-rate summary:
Average fill rate: 31.6%
Lowest fill: F-116 (Empty dropdown) at 0.0%
Most filled: F-109 (Internal notes) with 950 tickets carrying a value
```

The sample has 35 rows; the malformed row 21 and the
row with no title are skipped, so 33 fields are audited.
The headline numbers are 34 findings, 23 errors and 11
warnings, with 5 low-fill fields, 3 fields with no
description, 2 duplicate option cases, 1 overlapping
option pair, 2 duplicate titles, 1 field on no form, 1
required field on no form, 1 text field carrying
category data, and 2 forms over the required limit. The
worst cases are F-112, required to solve but on no
form, so no ticket can ever be solved, F-104, filled on
1.2 percent of tickets with no description and no form,
F-116, a dropdown with no options and 0 percent fill,
and the Default ticket form and Billing form, each
carrying 3 required-to-solve fields. F-110 is inactive
and switched off, so its 0 percent fill and empty forms
list produce no findings, and F-127 at exactly 5.0
percent passes while F-128 at 4.9 percent fails, which
is the fill boundary working as documented. The two
F-101 rows are two export rows sharing one field id,
scored separately by source line.

Use it as a CI gate: `--check` exits 1 when any error is
found, and 0 otherwise. On the sample above it exits 1:

```bash
python3 zendesk_field_doctor.py examples/sample.csv --as-of 2026-12-04 --check
```

On `examples/clean.csv`, four clean fields, it exits 0:

```
Fields: 4, active: 4, inactive: 0, dropdowns: 2, text fields: 2, findings: 0, errors: 0, warnings: 0, lowest fill: C-204 (Invoice number) at 30.0%
Low fill: 0, no description: 0, duplicate options: 0, overlapping options: 0, duplicate titles: 0, no forms: 0, required not on form: 0, text category data: 0, forms over required limit: 0

Per-field fill-rate table (lowest first):
field    title                    type           fill   with  total errors warnings score risk
C-204    Invoice number           text          30.0%    300   1000      0        0     0 LOW
C-203    Priority level           dropdown      69.0%    690   1000      0        0     0 LOW
C-202    Issue category           dropdown      72.0%    720   1000      0        0     0 LOW
C-201    Order number             text          85.0%    850   1000      0        0     0 LOW

Fill-rate summary:
Average fill rate: 64.0%
Lowest fill: C-204 (Invoice number) at 30.0%
Most filled: C-201 (Order number) with 850 tickets carrying a value

All fields clean.
```

The clean file also passes at the default "now" (checked
2026-12-04); the `--as-of` date in the commands above
pins the run so the output stays reproducible.

With `--strict`, `--check` also fails on warnings.
`examples/warnings-only.csv` has one field with no
description, one with overlapping options, and one with
an unknown fill rate, so it passes `--check` (exit 0)
and fails `--check --strict` (exit 1), with 3 findings,
0 errors, and 3 warnings:

```
WARNING [no-description] W-201: field has no description, so agents cannot tell what it is for
WARNING [overlapping-options] W-202: option labels 'billing' and 'billing issue' overlap, one is the other with extra words, so agents cannot tell them apart
WARNING [unknown-fill-rate] W-203: fill rate cannot be computed because tickets_with_value or total_tickets_sampled is missing or zero

Fields: 3, active: 3, inactive: 0, dropdowns: 1, text fields: 2, findings: 3, errors: 0, warnings: 3, lowest fill: W-201 (No description field) at 50.0%
Low fill: 0, no description: 1, duplicate options: 0, overlapping options: 1, duplicate titles: 0, no forms: 0, required not on form: 0, text category data: 0, forms over required limit: 0

Per-field fill-rate table (lowest first):
field    title                    type           fill   with  total errors warnings score risk
W-201    No description field     text          50.0%    500   1000      0        1     3 LOW
W-202    Overlapping options      dropdown      50.0%    500   1000      0        1     3 LOW
W-203    Unknown fill             text            n/a     10      -      0        1     3 LOW

Fill-rate summary:
Average fill rate: 50.0%
Lowest fill: W-201 (No description field) at 50.0%
Most filled: W-201 (No description field) with 500 tickets carrying a value
```

With a higher minimum fill the low-fill errors grow:

```bash
python3 zendesk_field_doctor.py examples/sample.csv --as-of 2026-12-04 --min-fill 10
```

That run gives 36 findings, 25 errors, and 11 warnings,
with 7 low-fill fields instead of 5: F-106 at 5.5 percent
and F-127 at exactly 5.0 percent join the list, while the
fields at exactly 10.0 percent still pass, because the
boundary is inclusive. With a
lower minimum the low-fill errors shrink:

```bash
python3 zendesk_field_doctor.py examples/sample.csv --as-of 2026-12-04 --min-fill 1
```

That run gives 30 findings, 19 errors, and 11 warnings,
with only 1 low-fill field left (F-116 at 0.0 percent).
With a higher required limit the over-required errors
drop out:

```bash
python3 zendesk_field_doctor.py examples/sample.csv --as-of 2026-12-04 --max-required 3
```

That run gives 32 findings, 21 errors, and 11 warnings,
with 0 forms over the required limit, since both forms
carry exactly 3 required-to-solve fields.

To audit only dropdown fields, run:

```bash
python3 zendesk_field_doctor.py examples/sample.csv --as-of 2026-12-04 --type dropdown
```

The filter applies to both text and JSON reports. Only the
selected type contributes to findings, fill-rate statistics,
duplicate title checks, and required-field counts per form.
Malformed rows and rows without a title or type are omitted
when the filter is active. Without `--type`, all rows are
audited as usual.

You can also pipe a CSV in on stdin instead of passing
a file:

```bash
cat fields.csv | python3 zendesk_field_doctor.py -
```

`--json` emits the summary, the per-field fill-rate
table, and the findings as JSON, and `--out` writes the
report to a file.

## Options

| Flag | Meaning |
| --- | --- |
| `--min-fill` | A field filled on less than this percent of sampled tickets is low fill (default: 5) |
| `--max-required` | A form with more required-to-solve fields than this is over the limit (default: 2) |
| `--as-of` | Date to compare last used dates against, for example 2026-12-04 (default: now) |
| `--type` | Audit only fields of one type (e.g. `dropdown` or `text`); see `--help` for all types |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error is found |
| `--strict` | With --check, also exit 1 on warnings |
| `--out` | Write the report to a file |

## Edge cases

* A row with too many or too few fields is a malformed-row
  error and is skipped; the rest of the file is still
  audited.
* A row with no field title is an empty-title error and
  is skipped.
* A bad date is an invalid-timestamp error, and the row is
  still audited on the fields that did parse, so one bad
  date never hides the other problems on the field.
* A bad count is an invalid-count error, and the row is
  still audited; the fill rate is then unknown, so the
  field also gets an unknown-fill-rate warning.
* Fill rate is tickets with a value divided by total
  tickets sampled, times 100. When either count is
  missing, when the total sampled is zero, or when more
  tickets carry a value than were sampled, the fill rate
  is unknown and shown as n/a in the table. The last
  case is also a fill-count-exceeds-total error.
* Boundary rules are inclusive: a fill rate exactly at
  `--min-fill` passes, one below fails, and a form with
  exactly `--max-required` required-to-solve fields
  passes, one more fails.
* Title comparison ignores case and separators, so
  `Order number`, `ORDER NUMBER`, and `Order-number`
  are the same title. Option label comparison works the
  same way, and option tag comparison ignores case.
* Overlap means one option label is the other with extra
  words, for example `Billing` and `Billing issue`. A
  shared prefix with no word boundary, such as `Billing`
  and `Billings`, is not an overlap.
* A text field counts as carrying category data when its
  sample values column lists 2 to 10 distinct short
  values, each 40 characters or fewer. One value is a
  constant, more than ten is an open-ended set, and a
  long value is prose, so none of those count. Textarea
  fields are not checked, and without a sample values
  column the check is skipped.
* A field required to solve on no form gets the
  required-not-on-form error, not the no-forms warning
  on top of it. A non-required field on no form gets the
  no-forms warning.
* The too-many-required check counts active
  required-to-solve fields per form, and emits one
  finding per form over the limit, naming the form and
  its required field ids. A field on two forms counts
  toward both.
* Inactive fields (active flag false) skip the low-fill,
  no-forms, and required-not-on-form checks, because
  they are switched off on purpose, but every other
  check still applies to them.
* The average fill rate and the lowest fill cover active
  fields only, because an inactive field sitting at 0
  percent is a choice, not a problem. Fields with an
  unknown fill rate are left out of both.
* Findings are attributed to fields by source line in
  the per-field fill-rate table, so two rows sharing one
  field id are scored separately.
* A blank line in the file is skipped silently. A field
  title longer than 24 characters is truncated in the
  fill-rate table.
* `--as-of` makes runs reproducible: without it, the
  future-timestamp check compares against the current
  time.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

123 tests, all passing: timestamp, count, flag, option,
and title parsing, header aliases and BOM handling,
duplicate field ids, malformed rows, empty titles,
invalid and future timestamps, invalid counts, option
count mismatches, fill counts above the total sampled,
invalid field types and flags, low-fill and unknown
fill-rate boundaries, no-description and no-forms
warnings, required-not-on-form, duplicate titles
including case and separator variants, duplicate and
overlapping options including tag duplicates, dropdowns
with no options, options on non-dropdown fields,
text-field category data including the 2, 10, and 11
value boundaries, too-many-required forms including the
exact limit and per-form counting, inactive exemptions,
summary counts and the per-field fill-rate table
including attribution by source line, text and JSON
output, and `--check` and `--strict` exit codes, plus
end-to-end runs of all three example files. The same
123 tests pass under pytest.

## License

MIT. See [LICENSE](LICENSE).
