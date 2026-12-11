# Dependencies and licenses

Review date: **2026-12-10**. Original application source, CSS and synthetic demonstration materials are MIT-licensed. Standard interface icons use Phosphor React 2.1.10 (MIT); the previous handcrafted SVG icon set was replaced. No
private project code, client data, stock images or external fonts were copied.
Dependencies and compiled output are not vendored in this repository.

## Reviewed inventories

- [Python](python-dependencies.json): 29 exact locked runtime/test distributions,
  with installed package license metadata and project links.
- [Frontend](frontend-dependencies.json): package-lock entries, exact versions,
  licenses and dev/optional flags, including optional platform packages.

Python licenses include MIT/MIT-0, BSD variants, Apache-2.0, PSF-2.0, MPL-2.0 and
**LGPL-3.0-only for psycopg and psycopg-binary**. Frontend expressions include MIT,
BSD-3-Clause, ISC, Apache-2.0 and MPL-2.0. No empty license field was accepted.

The MIT license covers original files, not a relicensing of those packages.
Psycopg is installed separately and is not modified or bundled here; its LGPL terms
and the wheel's included library notices remain applicable. Likewise, certifi and
optional fsevents retain MPL-2.0 terms. Pip/npm keep the installed distributions'
original license/notice files. An assembled binary/container distribution would
need its own notices/compliance review.

## Native tools

PostgreSQL, libpq, Node and Chromium retain their respective licenses/notices and
are installed separately. No database server, browser or model binary is included.
Local macOS verification used an official Postgres.app 3.0 / PostgreSQL 19 bundle
whose download hash was checked before use; it was copied only into ignored work
tooling, not installed as a system application or published with the code.

## Advisory checks

[`pip-audit`](evidence/python-audit.json) returned **zero known vulnerabilities**
for the 29-distribution lock. [`npm audit`](evidence/frontend-audit.json) returned
**zero advisories** for the frontend lock. These dated advisory-database checks do
not guarantee that no issue can exist or appear later.

This is a dependency/license metadata review, not a legal opinion or a general
security certification. No new rights were assigned to any private application.

The generated visual in `docs/design/selected-concept.png` is a labelled design target. Actual application captures are used in the public walkthrough. System fonts are referenced without bundling font files. Phosphor React is restored from its exact npm lock and retains its upstream MIT notice in the installed package; no third-party source is vendored.

## Current 1.2 presentation

Current product screenshots are actual captures of original synthetic local workflows. Generated images under docs/design are labelled visual targets and are not product screenshots or browser evidence. System fonts are not redistributed. The only added locked package relative to the previous main release is Phosphor React 2.1.10 (MIT); other package versions remain unchanged. Original dependency licenses and notices remain applicable.
