import io
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from escrow_analysis_check.cli import check_text, main

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
APPENDIX_E = (SAMPLES / "appendix-e.csv").read_text(encoding="utf-8")
CUSHION = "cushion one-sixth=260.00 two-months=260.00\n"
ZERO = (
    "summary trial-balance=0 cushion-cap=0 payment-cap=0 surplus-rule=0 "
    "shortage-rule=0 surplus-not-current=0\n"
)


def run(argv: List[str], stdin: bytes = b"") -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(argv, io.BytesIO(stdin), out, err)
    return code, out.getvalue(), err.getvalue()


def run_sample(name: str) -> Tuple[int, str, str]:
    return run([str(SAMPLES / name)])


def with_header(changes: Dict[str, Optional[str]]) -> str:
    """The Appendix E sample with header keys changed, added, or removed (None)."""
    lines = APPENDIX_E.split("\n")
    head = [line for line in lines if line.startswith("#")]
    body = [line for line in lines if not line.startswith("#")]
    keys = [line[2:].split(":", 1)[0] for line in head]
    values = {k: line.split(": ", 1)[1] for k, line in zip(keys, head)}
    for key, value in changes.items():
        if value is None:
            values.pop(key, None)
        else:
            values[key] = value
    return "\n".join(["# %s: %s" % (k, v) for k, v in values.items()] + body)


class SampleTests(unittest.TestCase):
    def test_appendix_e_exits_0(self) -> None:
        self.assertEqual(run_sample("appendix-e.csv"), (0, CUSHION + ZERO, ""))

    def test_appendix_e_plus_one_fails(self) -> None:
        code, out, err = run_sample("appendix-e-plus-one.csv")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("cushion-cap row 6: lowest balance 261.00 exceeds cap 260.00\n", out)

    def test_arithmetic_error_row(self) -> None:
        code, out, err = run_sample("arithmetic-error.csv")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("trial-balance row 4: expected 700.00 stated 710.00\n", out)
        self.assertIn("trial-balance=1 ", out)

    def test_cushion_over_cap(self) -> None:
        code, out, err = run_sample("cushion-over.csv")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("cushion-cap row 6: lowest balance 520.00 exceeds cap 260.00\n", out)

    def test_state_cap_fails_appendix_e(self) -> None:
        code, out, err = run_sample("state-cap.csv")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("cushion-cap row 6: lowest balance 260.00 exceeds cap 200.00\n", out)

    def test_negative_low(self) -> None:
        code, out, err = run_sample("negative-low.csv")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("cushion-cap row 6: negative-low -380.00\n", out)

    def test_payment_over_cap(self) -> None:
        code, out, err = run_sample("payment-over.csv")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("payment-cap header: monthly payment 131.00 exceeds limit 130.00\n", out)
        self.assertIn("cushion one-sixth=260.00 two-months=262.00\n", out)

    def test_surplus_50_credit_fails(self) -> None:
        code, out, err = run_sample("surplus-50-credit.csv")
        self.assertEqual((code, err), (1, ""))
        self.assertIn(
            "surplus-rule header: handling credit_next_year not allowed for a surplus "
            "of 50.00 (allowed: refund_30_days)\n",
            out,
        )

    def test_surplus_49_99_credit_passes(self) -> None:
        self.assertEqual(run_sample("surplus-49-99-credit.csv"), (0, CUSHION + ZERO, ""))

    def test_surplus_not_current_warning_exits_0(self) -> None:
        code, out, err = run_sample("surplus-not-current.csv")
        self.assertEqual((code, err), (0, ""))
        self.assertIn(
            "surplus-not-current header: borrower not current; the refund rule does not apply\n",
            out,
        )
        self.assertIn("surplus-not-current=1\n", out)

    def test_shortage_lump_sum_fails(self) -> None:
        code, out, err = run_sample("shortage-lump-sum.csv")
        self.assertEqual((code, err), (1, ""))
        self.assertIn(
            "shortage-rule header: handling lump_sum not allowed for a shortage of 130.00, "
            "one month or more (allowed: none repay_monthly_<n> n>=12)\n",
            out,
        )

    def test_shortage_12_months_passes(self) -> None:
        code, out, err = run_sample("shortage-12-months.csv")
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith(ZERO))

    def test_deficiency_2_months_passes(self) -> None:
        code, out, err = run_sample("deficiency-2-months.csv")
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith(ZERO))

    def test_malformed_exits_2(self) -> None:
        self.assertEqual(
            run_sample("malformed.csv"), (2, "", "error: expected 12 data rows, found 11\n")
        )


class RuleTests(unittest.TestCase):
    def test_shortage_under_month_30_days_passes(self) -> None:
        text = with_header({"analysis_result": "shortage", "amount": "129.99", "handling": "repay_30_days"})
        self.assertEqual(check_text(text), (CUSHION + ZERO, 0))

    def test_shortage_one_month_30_days_fails(self) -> None:
        text = with_header({"analysis_result": "shortage", "amount": "130.00", "handling": "repay_30_days"})
        out, code = check_text(text)
        self.assertEqual(code, 1)
        self.assertIn("shortage-rule header: handling repay_30_days not allowed", out)

    def test_shortage_11_months_fails(self) -> None:
        text = with_header({
            "analysis_result": "shortage", "amount": "10.00", "handling": "repay_monthly_11",
            "monthly_escrow_payment": "130.00",
        })
        out, code = check_text(text)
        self.assertEqual(code, 1)
        self.assertIn(
            "shortage-rule header: handling repay_monthly_11 not allowed for a shortage of "
            "10.00, under one month (allowed: none repay_monthly_<n> n>=12 repay_30_days)\n",
            out,
        )

    def test_lump_sum_under_month_fails(self) -> None:
        text = with_header({"analysis_result": "deficiency", "amount": "20.00", "handling": "lump_sum"})
        out, code = check_text(text)
        self.assertEqual(code, 1)
        self.assertIn("shortage-rule header: handling lump_sum not allowed for a deficiency", out)

    def test_deficiency_one_month_30_days_fails(self) -> None:
        text = with_header({"analysis_result": "deficiency", "amount": "200.00", "handling": "repay_30_days"})
        out, code = check_text(text)
        self.assertEqual(code, 1)
        self.assertIn("(allowed: none repay_monthly_<n> n>=2)\n", out)

    def test_deficiency_not_current_exempts_repayment_rules(self) -> None:
        for handling in ("repay_30_days", "lump_sum", "repay_monthly_1"):
            text = with_header({
                "borrower_current": "no",
                "analysis_result": "deficiency",
                "amount": "200.00",
                "handling": handling,
            })
            self.assertEqual(check_text(text), (CUSHION + ZERO, 0))

    def test_shortage_not_current_still_enforces_repayment_rules(self) -> None:
        text = with_header({
            "borrower_current": "no",
            "analysis_result": "shortage",
            "amount": "200.00",
            "handling": "repay_30_days",
        })
        out, code = check_text(text)
        self.assertEqual(code, 1)
        self.assertIn("shortage-rule header: handling repay_30_days not allowed for a shortage", out)

    def test_shortage_none_passes(self) -> None:
        text = with_header({"analysis_result": "shortage", "amount": "500.00", "handling": "none"})
        self.assertEqual(check_text(text), (CUSHION + ZERO, 0))

    def test_payment_cap_with_repayment_rounds_up(self) -> None:
        base = {"analysis_result": "shortage", "amount": "130.00", "handling": "repay_monthly_12"}
        ok = dict(base, monthly_escrow_payment="140.85")
        self.assertEqual(check_text(with_header(ok))[1], 0)
        over = dict(base, monthly_escrow_payment="140.86")
        out, code = check_text(with_header(over))
        self.assertEqual(code, 1)
        self.assertIn("payment-cap header: monthly payment 140.86 exceeds limit 140.84\n", out)

    def test_surplus_refund_passes(self) -> None:
        text = with_header({"analysis_result": "surplus", "amount": "80.00", "handling": "refund_30_days"})
        self.assertEqual(check_text(text), (CUSHION + ZERO, 0))

    def test_surplus_none_under_50_fails(self) -> None:
        text = with_header({"analysis_result": "surplus", "amount": "20.00", "handling": "none"})
        out, code = check_text(text)
        self.assertEqual(code, 1)
        self.assertIn("(allowed: refund_30_days credit_next_year)\n", out)

    def test_annual_disbursements_header_used(self) -> None:
        out, code = check_text(with_header({"annual_disbursements": "1200.00"}))
        self.assertEqual(code, 1)
        self.assertIn("cushion-cap row 6: lowest balance 260.00 exceeds cap 200.00\n", out)
        self.assertIn("payment-cap header: monthly payment 130.00 exceeds limit 100.00\n", out)

    def test_higher_cushion_cap_header_keeps_one_sixth(self) -> None:
        self.assertEqual(check_text(with_header({"cushion_cap": "900.00"})), (CUSHION + ZERO, 0))

    def test_one_cent_tolerance(self) -> None:
        text = APPENDIX_E.replace("Jul,130.00,500.00,670.00", "Jul,130.00,500.00,670.01")
        self.assertEqual(check_text(text)[1], 0)
        text = APPENDIX_E.replace("Jul,130.00,500.00,670.00", "Jul,130.00,500.00,670.02")
        out, code = check_text(text)
        self.assertEqual(code, 1)
        self.assertIn("trial-balance row 1: expected 670.00 stated 670.02\n", out)

    def test_crlf_and_blank_lines_accepted(self) -> None:
        text = APPENDIX_E.replace("\n", "\r\n").replace("month,", "\r\nmonth,")
        self.assertEqual(check_text(text), (CUSHION + ZERO, 0))


class ErrorTests(unittest.TestCase):
    def check_error(self, text: str, message: str) -> None:
        self.assertEqual(run(["-"], text.encode("utf-8")), (2, "", "error: %s\n" % message))

    def test_no_args_exits_2(self) -> None:
        self.assertEqual(run([]), (2, "", "error: expected one FILE argument (or - for stdin)\n"))

    def test_option_exits_2(self) -> None:
        self.assertEqual(
            run(["--fix"]), (2, "", "error: expected one FILE argument (or - for stdin)\n")
        )

    def test_stdin_ok(self) -> None:
        self.assertEqual(run(["-"], APPENDIX_E.encode("utf-8")), (0, CUSHION + ZERO, ""))

    def test_non_utf8_exits_2(self) -> None:
        self.assertEqual(run(["-"], b"# amount: \xff\n"), (2, "", "error: input is not UTF-8\n"))

    def test_too_large_exits_2(self) -> None:
        self.assertEqual(run(["-"], b"#" * 1048577), (2, "", "error: input is too large\n"))

    def test_unknown_key_exits_2(self) -> None:
        self.check_error("# rate: 5\n" + APPENDIX_E, "line 1: unknown key")

    def test_duplicate_key_exits_2(self) -> None:
        self.check_error("# handling: none\n" + APPENDIX_E, "line 6: duplicate key")

    def test_missing_key_exits_2(self) -> None:
        self.check_error(with_header({"borrower_current": None}), "missing key borrower_current")

    def test_non_numeric_money_exits_2(self) -> None:
        text = APPENDIX_E.replace("Aug,130.00,0.00,800.00", "Aug,130.00,zero,800.00")
        self.check_error(text, "line 8: bad money value")

    def test_bad_handling_exits_2(self) -> None:
        self.check_error(
            with_header({"analysis_result": "shortage", "amount": "5.00", "handling": "repay_monthly_0"}),
            "line 5: bad value for handling",
        )

    def test_missing_amount_exits_2(self) -> None:
        self.check_error(with_header({"analysis_result": "surplus"}), "missing key amount")

    def test_none_with_handling_exits_2(self) -> None:
        self.check_error(
            with_header({"handling": "refund_30_days"}),
            "handling must be none when analysis_result is none",
        )

    def test_wrong_columns_exits_2(self) -> None:
        self.check_error(
            APPENDIX_E.replace("month,payment,", "month,pay,"),
            "expected column header month,payment,disbursement,stated_balance",
        )

    def test_unreadable_file_exits_2(self) -> None:
        def fail(path: str) -> bytes:
            raise OSError("no")

        out, err = io.StringIO(), io.StringIO()
        code = main(["x.csv"], io.BytesIO(b""), out, err, read_bytes=fail)
        self.assertEqual((code, out.getvalue(), err.getvalue()), (2, "", "error: cannot read input\n"))


if __name__ == "__main__":
    unittest.main()
