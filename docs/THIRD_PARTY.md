# Dependencies and licenses

Review date: **2026-12-10**. Original application source, geometric SVG icons,
CSS illustration and synthetic demonstration materials are MIT-licensed. No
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
