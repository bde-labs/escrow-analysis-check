# escrow-analysis-check

Check one 12-month mortgage escrow projection against Regulation X aggregate rules.

[![Checks](https://github.com/bde-labs/escrow-analysis-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/escrow-analysis-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own projection
uvx --from git+https://github.com/bde-labs/escrow-analysis-check escrow-analysis-check path/to/projection.csv

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/escrow-analysis-check
escrow-analysis-check path/to/projection.csv

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/escrow-analysis-check.git && cd escrow-analysis-check
python3 -B -m escrow_analysis_check samples/appendix-e.csv
```

The bundled Appendix E sample exits 0:

```
cushion one-sixth=260.00 two-months=260.00
summary trial-balance=0 cushion-cap=0 payment-cap=0 surplus-rule=0 shortage-rule=0 surplus-not-current=0
```

Offline checker for one made-up mortgage escrow projection: 12 months of escrow payments in and tax and insurance disbursements out, as a CSV with a short header. It checks the arithmetic and the limits in the federal escrow rule, Regulation X, 12 CFR 1024.17, using aggregate accounting. It only reads the file.

This is an arithmetic and rule-shape check for engineering and teaching. It is not legal advice. It does not know state-law cushion limits unless you give one (`cushion_cap`). A clean result does not mean a statement complies.

## Usage

```bash
python3 -B -m escrow_analysis_check samples/appendix-e.csv
```

Pass `-` to read stdin. Exit 0: no findings (the `surplus-not-current` warning may be printed). Exit 1: at least one finding. Exit 2: the input could not be read, was not UTF-8, was larger than 1 MiB, or was malformed (wrong row count, a bad money value, an unknown, duplicate or missing key).

## Input

```text
# starting_balance: 1040.00
# monthly_escrow_payment: 130.00
# borrower_current: yes
# analysis_result: none
# handling: none
month,payment,disbursement,stated_balance
Jul,130.00,500.00,670.00
...
```

Header keys: `starting_balance`, `monthly_escrow_payment`, `borrower_current` (`yes` or `no`), `analysis_result` (`surplus`, `shortage`, `deficiency` or `none`), `amount` (required unless the result is `none`), `handling` (`refund_30_days`, `credit_next_year`, `none`, `repay_30_days`, `repay_monthly_<n>` with n from 1 to 999, or `lump_sum`), and optionally `annual_disbursements` (default: the sum of the disbursement column) and `cushion_cap` (a lower state-law or loan-document cap). Money is plain digits with at most two decimals, up to 999,999,999.99. Only balances may be negative. Exactly 12 data rows follow the column line. Blank lines are ignored. Values are compared with `decimal.Decimal` and a stated one-cent tolerance, because the rule does not say how servicing systems round.

## Checks

| Check id | Rule |
|---|---|
| `trial-balance` | Each `stated_balance` equals the previous balance (row 1: `starting_balance`) plus `payment` minus `disbursement`, within one cent. Only the first wrong row is reported. (1024.17(d)(2)(i)(A)) |
| `cushion-cap` | The lowest recomputed month-end balance is at most one-sixth of annual disbursements, or `cushion_cap` if that is lower, and not below zero (`negative-low`, because step (d)(2)(i)(B) was not applied). For a declared `shortage` (adding back its remaining unpaid amount) or a declared `deficiency` with a negative `starting_balance` matching `-amount` within one cent (adding back the step (d)(2)(i)(B) zero-floor starting balance plus the remaining unpaid deficiency) using permitted handling, both the zero floor and the cushion cap are checked against that reconstructed implied target balance. (1024.17(c)(1), (c)(5), (c)(8), (d)(2)(ii), (f)(3), (f)(4)) |
| `payment-cap` | `monthly_escrow_payment` and each projected row's `payment` are at most annual disbursements / 12, plus `amount` / n rounded up to the cent during the first `n` months when a shortage or deficiency uses `repay_monthly_<n>`, or plus `amount` in row 1 when `repay_30_days` is permitted or when a non-current borrower's deficiency uses `lump_sum`. (1024.17(c)(1)(ii)) |
| `surplus-rule` | For a current borrower, a surplus of 50.00 or more must use `refund_30_days`; below 50.00, `refund_30_days` or `credit_next_year`. (1024.17(f)(2)) |
| `shortage-rule` | One month is annual disbursements / 12. A shortage of one month or more allows `none` or `repay_monthly_<n>` with n >= 12; under one month, `repay_30_days` is also allowed. For a current borrower, a deficiency of one month or more allows `none` or `repay_monthly_<n>` with n >= 2; under one month, `repay_30_days` is also allowed. When `borrower_current` is `no`, the deficiency repayment restrictions do not apply (1024.17(f)(4)(iii)). `lump_sum` is never one of the listed options when these restrictions apply (CFPB Supervisory Highlights, Issue 22). When a declared `deficiency` has a negative `starting_balance`, `amount` must equal `-starting_balance` within one cent. (1024.17(b), (f)(3), (f)(4)) |
| `surplus-not-current` | Warning: a surplus for a borrower who is not current. The refund rule does not apply, and the exit code does not change. |

Every report also prints `cushion one-sixth=<x> two-months=<y>`: the one-sixth figure used by the lowest-balance test, and the two-months-of-payments figure from step (d)(2)(i)(C) (two times `monthly_escrow_payment`, not netted for prior-year adjustments). The two agree only when the payment is exactly one-twelfth of annual disbursements.

Not checked: single-item analysis, short years, servicing transfers, multi-year items such as 3-year flood premiums, disbursement timing, force-placed insurance, whether `annual_disbursements` matches the disbursement column, and generating or fixing statements.

## Sources

- 12 CFR 1024.17: https://www.ecfr.gov/current/title-12/chapter-X/part-1024/subpart-B/section-1024.17
- Appendix E to Part 1024 (the aggregate example in `samples/appendix-e.csv`): https://www.ecfr.gov/current/title-12/chapter-X/part-1024/appendix-Appendix%20E%20to%20Part%201024
- CFPB Supervisory Highlights, Issue 22: https://files.consumerfinance.gov/f/documents/cfpb_supervisory-highlights_issue-22_2020-09.pdf

The regulation text is a US government work. No code was copied from existing escrow calculators.

## Samples

Synthetic schedules with made-up amounts only, in `samples/`. `appendix-e.csv` reproduces the Appendix E aggregate example: $1,560 of annual disbursements ($500 July, $360 September, $700 December), a $130 payment, a $1,040 starting balance and a December low of $260.

## Check

`bash check` runs the tests and a short CLI smoke test. Run it from this directory as the repository root.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/escrow-analysis-check/issues) or start a [discussion](https://github.com/bde-labs/escrow-analysis-check/discussions). Run `bash check` from the repository root to verify all tests offline.
