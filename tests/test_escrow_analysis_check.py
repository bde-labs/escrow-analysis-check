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
        text = (
            "# starting_balance: 910.01\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_30_days\n"
            "# amount: 129.99\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,540.01\n"
            "Aug,130.00,0.00,670.01\n"
            "Sep,130.00,360.00,440.01\n"
            "Oct,130.00,0.00,570.01\n"
            "Nov,130.00,0.00,700.01\n"
            "Dec,130.00,700.00,130.01\n"
            "Jan,130.00,0.00,260.01\n"
            "Feb,130.00,0.00,390.01\n"
            "Mar,130.00,0.00,520.01\n"
            "Apr,130.00,0.00,650.01\n"
            "May,130.00,0.00,780.01\n"
            "Jun,130.00,0.00,910.01\n"
        )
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
        text = (
            "# starting_balance: 540.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: none\n"
            "# amount: 500.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,170.00\n"
            "Aug,130.00,0.00,300.00\n"
            "Sep,130.00,360.00,70.00\n"
            "Oct,130.00,0.00,200.00\n"
            "Nov,130.00,0.00,330.00\n"
            "Dec,130.00,700.00,-240.00\n"
            "Jan,130.00,0.00,-110.00\n"
            "Feb,130.00,0.00,20.00\n"
            "Mar,130.00,0.00,150.00\n"
            "Apr,130.00,0.00,280.00\n"
            "May,130.00,0.00,410.00\n"
            "Jun,130.00,0.00,540.00\n"
        )
        self.assertEqual(check_text(text), (CUSHION + ZERO, 0))

    def test_positive_actual_low_with_overcapped_shortage_fails(self) -> None:
        over = with_header({"analysis_result": "shortage", "amount": "100.00", "handling": "none"})
        out, code = check_text(over)
        self.assertEqual(code, 1)
        self.assertIn("cushion-cap row 6: lowest balance 360.00 exceeds cap 260.00\n", out)

        within = (
            "# starting_balance: 940.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: none\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,570.00\n"
            "Aug,130.00,0.00,700.00\n"
            "Sep,130.00,360.00,470.00\n"
            "Oct,130.00,0.00,600.00\n"
            "Nov,130.00,0.00,730.00\n"
            "Dec,130.00,700.00,160.00\n"
            "Jan,130.00,0.00,290.00\n"
            "Feb,130.00,0.00,420.00\n"
            "Mar,130.00,0.00,550.00\n"
            "Apr,130.00,0.00,680.00\n"
            "May,130.00,0.00,810.00\n"
            "Jun,130.00,0.00,940.00\n"
        )
        self.assertEqual(check_text(within), (CUSHION + ZERO, 0))

    def test_unpaid_shortage_negative_actual_balance_passes(self) -> None:
        unpaid_shortage = (
            "# starting_balance: 0.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: none\n"
            "# amount: 1040.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,-370.00\n"
            "Aug,130.00,0.00,-240.00\n"
            "Sep,130.00,360.00,-470.00\n"
            "Oct,130.00,0.00,-340.00\n"
            "Nov,130.00,0.00,-210.00\n"
            "Dec,130.00,700.00,-780.00\n"
            "Jan,130.00,0.00,-650.00\n"
            "Feb,130.00,0.00,-520.00\n"
            "Mar,130.00,0.00,-390.00\n"
            "Apr,130.00,0.00,-260.00\n"
            "May,130.00,0.00,-130.00\n"
            "Jun,130.00,0.00,0.00\n"
        )
        self.assertEqual(check_text(unpaid_shortage), (CUSHION + ZERO, 0))

        under_declared = unpaid_shortage.replace("# amount: 1040.00", "# amount: 500.00")
        out_neg, code_neg = check_text(under_declared)
        self.assertEqual(code_neg, 1)
        self.assertIn("cushion-cap row 6: negative-low -280.00\n", out_neg)

        over_cap = unpaid_shortage.replace("# amount: 1040.00", "# amount: 1200.00")
        out_cap, code_cap = check_text(over_cap)
        self.assertEqual(code_cap, 1)
        self.assertIn("cushion-cap row 6: lowest balance 420.00 exceeds cap 260.00\n", out_cap)

    def test_monthly_shortage_repayment_negative_intermediate_balance_passes(self) -> None:
        repaying = (
            "# starting_balance: 0.00\n"
            "# monthly_escrow_payment: 216.67\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_monthly_12\n"
            "# amount: 1040.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,216.67,500.00,-283.33\n"
            "Aug,216.67,0.00,-66.66\n"
            "Sep,216.67,360.00,-209.99\n"
            "Oct,216.67,0.00,6.68\n"
            "Nov,216.67,0.00,223.35\n"
            "Dec,216.67,700.00,-259.98\n"
            "Jan,216.67,0.00,-43.31\n"
            "Feb,216.67,0.00,173.36\n"
            "Mar,216.67,0.00,390.03\n"
            "Apr,216.67,0.00,606.70\n"
            "May,216.67,0.00,823.37\n"
            "Jun,216.67,0.00,1040.04\n"
        )
        out, code = check_text(repaying)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.endswith(ZERO), out)

        over_cap = (
            "# starting_balance: 0.00\n"
            "# monthly_escrow_payment: 230.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_monthly_12\n"
            "# amount: 1200.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,230.00,500.00,-270.00\n"
            "Aug,230.00,0.00,-40.00\n"
            "Sep,230.00,360.00,-170.00\n"
            "Oct,230.00,0.00,60.00\n"
            "Nov,230.00,0.00,290.00\n"
            "Dec,230.00,700.00,-180.00\n"
            "Jan,230.00,0.00,50.00\n"
            "Feb,230.00,0.00,280.00\n"
            "Mar,230.00,0.00,510.00\n"
            "Apr,230.00,0.00,740.00\n"
            "May,230.00,0.00,970.00\n"
            "Jun,230.00,0.00,1200.00\n"
        )
        out_cap, code_cap = check_text(over_cap)
        self.assertEqual(code_cap, 1)
        self.assertIn("cushion-cap row 6: lowest balance 420.00 exceeds cap 260.00\n", out_cap)

        under_collected = repaying.replace("# amount: 1040.00", "# amount: 1200.00")
        out_under, code_under = check_text(under_collected)
        self.assertEqual(code_under, 1)
        self.assertIn("cushion-cap row 1: negative-low -283.33\n", out_under)

        omitted_all = (
            "# starting_balance: 0.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_monthly_12\n"
            "# amount: 1040.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,-370.00\n"
            "Aug,130.00,0.00,-240.00\n"
            "Sep,130.00,360.00,-470.00\n"
            "Oct,130.00,0.00,-340.00\n"
            "Nov,130.00,0.00,-210.00\n"
            "Dec,130.00,700.00,-780.00\n"
            "Jan,130.00,0.00,-650.00\n"
            "Feb,130.00,0.00,-520.00\n"
            "Mar,130.00,0.00,-390.00\n"
            "Apr,130.00,0.00,-260.00\n"
            "May,130.00,0.00,-130.00\n"
            "Jun,130.00,0.00,0.00\n"
        )
        out_omit, code_omit = check_text(omitted_all)
        self.assertEqual(code_omit, 1)
        self.assertIn("cushion-cap row 6: negative-low -780.00\n", out_omit)

        omitted_mid = (
            "# starting_balance: 540.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_monthly_12\n"
            "# amount: 500.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,170.00\n"
            "Aug,130.00,0.00,300.00\n"
            "Sep,130.00,360.00,70.00\n"
            "Oct,130.00,0.00,200.00\n"
            "Nov,130.00,0.00,330.00\n"
            "Dec,130.00,700.00,-240.00\n"
            "Jan,130.00,0.00,-110.00\n"
            "Feb,130.00,0.00,20.00\n"
            "Mar,130.00,0.00,150.00\n"
            "Apr,130.00,0.00,280.00\n"
            "May,130.00,0.00,410.00\n"
            "Jun,130.00,0.00,540.00\n"
        )
        out_mid, code_mid = check_text(omitted_mid)
        self.assertEqual(code_mid, 1)
        self.assertIn("cushion-cap row 6: negative-low -240.00\n", out_mid)

        omitted_deficiency = (
            "# starting_balance: -100.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: deficiency\n"
            "# handling: repay_monthly_2\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,-470.00\n"
            "Aug,130.00,0.00,-340.00\n"
            "Sep,130.00,360.00,-570.00\n"
            "Oct,130.00,0.00,-440.00\n"
            "Nov,130.00,0.00,-310.00\n"
            "Dec,130.00,700.00,-880.00\n"
            "Jan,130.00,0.00,-750.00\n"
            "Feb,130.00,0.00,-620.00\n"
            "Mar,130.00,0.00,-490.00\n"
            "Apr,130.00,0.00,-360.00\n"
            "May,130.00,0.00,-230.00\n"
            "Jun,130.00,0.00,-100.00\n"
        )
        out_def, code_def = check_text(omitted_deficiency)
        self.assertEqual(code_def, 1)
        self.assertIn("cushion-cap row 6: negative-low -880.00\n", out_def)

        under_collected_pos_low = (
            "# starting_balance: 980.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_monthly_12\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,610.00\n"
            "Aug,130.00,0.00,740.00\n"
            "Sep,130.00,360.00,510.00\n"
            "Oct,130.00,0.00,640.00\n"
            "Nov,130.00,0.00,770.00\n"
            "Dec,130.00,700.00,200.00\n"
            "Jan,130.00,0.00,330.00\n"
            "Feb,130.00,0.00,460.00\n"
            "Mar,130.00,0.00,590.00\n"
            "Apr,130.00,0.00,720.00\n"
            "May,130.00,0.00,850.00\n"
            "Jun,130.00,0.00,980.00\n"
        )
        out_pos, code_pos = check_text(under_collected_pos_low)
        self.assertEqual(code_pos, 1)
        self.assertIn("cushion-cap row 6: lowest balance 300.00 exceeds cap 260.00\n", out_pos)

        partial_under_pos_low = (
            "# starting_balance: 980.00\n"
            "# monthly_escrow_payment: 134.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_monthly_12\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,134.00,500.00,614.00\n"
            "Aug,134.00,0.00,748.00\n"
            "Sep,134.00,360.00,522.00\n"
            "Oct,134.00,0.00,656.00\n"
            "Nov,134.00,0.00,790.00\n"
            "Dec,134.00,700.00,224.00\n"
            "Jan,134.00,0.00,358.00\n"
            "Feb,134.00,0.00,492.00\n"
            "Mar,134.00,0.00,626.00\n"
            "Apr,134.00,0.00,760.00\n"
            "May,134.00,0.00,894.00\n"
            "Jun,134.00,0.00,1028.00\n"
        )
        out_part, code_part = check_text(partial_under_pos_low)
        self.assertEqual(code_part, 1)
        self.assertIn("cushion-cap row 6: lowest balance 300.00 exceeds cap 260.00\n", out_part)

    def test_one_time_repayment_omitted_does_not_mask_negative_low(self) -> None:
        omitted_30d = (
            "# starting_balance: 680.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_30_days\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,310.00\n"
            "Aug,130.00,0.00,440.00\n"
            "Sep,130.00,360.00,210.00\n"
            "Oct,130.00,0.00,340.00\n"
            "Nov,130.00,0.00,470.00\n"
            "Dec,130.00,700.00,-100.00\n"
            "Jan,130.00,0.00,30.00\n"
            "Feb,130.00,0.00,160.00\n"
            "Mar,130.00,0.00,290.00\n"
            "Apr,130.00,0.00,420.00\n"
            "May,130.00,0.00,550.00\n"
            "Jun,130.00,0.00,680.00\n"
        )
        out_30d, code_30d = check_text(omitted_30d)
        self.assertEqual(code_30d, 1)
        self.assertIn("cushion-cap row 6: negative-low -100.00\n", out_30d)

        partial_30d = (
            "# starting_balance: 680.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_30_days\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,180.00,500.00,360.00\n"
            "Aug,130.00,0.00,490.00\n"
            "Sep,130.00,360.00,260.00\n"
            "Oct,130.00,0.00,390.00\n"
            "Nov,130.00,0.00,520.00\n"
            "Dec,130.00,700.00,-50.00\n"
            "Jan,130.00,0.00,80.00\n"
            "Feb,130.00,0.00,210.00\n"
            "Mar,130.00,0.00,340.00\n"
            "Apr,130.00,0.00,470.00\n"
            "May,130.00,0.00,600.00\n"
            "Jun,130.00,0.00,730.00\n"
        )
        out_p30, code_p30 = check_text(partial_30d)
        self.assertEqual(code_p30, 1)
        self.assertIn("cushion-cap row 6: negative-low -50.00\n", out_p30)

        collected_30d = (
            "# starting_balance: 680.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_30_days\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,230.00,500.00,410.00\n"
            "Aug,130.00,0.00,540.00\n"
            "Sep,130.00,360.00,310.00\n"
            "Oct,130.00,0.00,440.00\n"
            "Nov,130.00,0.00,570.00\n"
            "Dec,130.00,700.00,0.00\n"
            "Jan,130.00,0.00,130.00\n"
            "Feb,130.00,0.00,260.00\n"
            "Mar,130.00,0.00,390.00\n"
            "Apr,130.00,0.00,520.00\n"
            "May,130.00,0.00,650.00\n"
            "Jun,130.00,0.00,780.00\n"
        )
        self.assertEqual(check_text(collected_30d), (CUSHION + ZERO, 0))

        omitted_lump = (
            "# starting_balance: -100.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: no\n"
            "# analysis_result: deficiency\n"
            "# handling: lump_sum\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,-470.00\n"
            "Aug,130.00,0.00,-340.00\n"
            "Sep,130.00,360.00,-570.00\n"
            "Oct,130.00,0.00,-440.00\n"
            "Nov,130.00,0.00,-310.00\n"
            "Dec,130.00,700.00,-880.00\n"
            "Jan,130.00,0.00,-750.00\n"
            "Feb,130.00,0.00,-620.00\n"
            "Mar,130.00,0.00,-490.00\n"
            "Apr,130.00,0.00,-360.00\n"
            "May,130.00,0.00,-230.00\n"
            "Jun,130.00,0.00,-100.00\n"
        )
        out_lump, code_lump = check_text(omitted_lump)
        self.assertEqual(code_lump, 1)
        self.assertIn("cushion-cap row 6: negative-low -880.00\n", out_lump)

        collected_lump = (
            "# starting_balance: -100.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: no\n"
            "# analysis_result: deficiency\n"
            "# handling: lump_sum\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,230.00,500.00,-370.00\n"
            "Aug,130.00,0.00,-240.00\n"
            "Sep,130.00,360.00,-470.00\n"
            "Oct,130.00,0.00,-340.00\n"
            "Nov,130.00,0.00,-210.00\n"
            "Dec,130.00,700.00,-780.00\n"
            "Jan,130.00,0.00,-650.00\n"
            "Feb,130.00,0.00,-520.00\n"
            "Mar,130.00,0.00,-390.00\n"
            "Apr,130.00,0.00,-260.00\n"
            "May,130.00,0.00,-130.00\n"
            "Jun,130.00,0.00,0.00\n"
        )
        self.assertEqual(check_text(collected_lump), (CUSHION + ZERO, 0))

    def test_unpaid_deficiency_negative_starting_balance_passes(self) -> None:
        unpaid_deficiency = (
            "# starting_balance: -100.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: deficiency\n"
            "# handling: none\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,-470.00\n"
            "Aug,130.00,0.00,-340.00\n"
            "Sep,130.00,360.00,-570.00\n"
            "Oct,130.00,0.00,-440.00\n"
            "Nov,130.00,0.00,-310.00\n"
            "Dec,130.00,700.00,-880.00\n"
            "Jan,130.00,0.00,-750.00\n"
            "Feb,130.00,0.00,-620.00\n"
            "Mar,130.00,0.00,-490.00\n"
            "Apr,130.00,0.00,-360.00\n"
            "May,130.00,0.00,-230.00\n"
            "Jun,130.00,0.00,-100.00\n"
        )
        self.assertEqual(check_text(unpaid_deficiency), (CUSHION + ZERO, 0))

        under_declared = unpaid_deficiency.replace("# amount: 100.00", "# amount: 50.00")
        out_neg, code_neg = check_text(under_declared)
        self.assertEqual(code_neg, 1)
        self.assertIn("cushion-cap row 6: negative-low -880.00\n", out_neg)
        self.assertIn(
            "shortage-rule header: deficiency amount 50.00 does not match negative starting balance -100.00\n",
            out_neg,
        )

        over_declared = unpaid_deficiency.replace("# amount: 100.00", "# amount: 200.00")
        out_over, code_over = check_text(over_declared)
        self.assertEqual(code_over, 1)
        self.assertIn("cushion-cap row 6: negative-low -880.00\n", out_over)
        self.assertIn(
            "shortage-rule header: deficiency amount 200.00 does not match negative starting balance -100.00\n",
            out_over,
        )

        positive_low_over_declared = (
            "# starting_balance: -100.00\n"
            "# monthly_escrow_payment: 230.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: deficiency\n"
            "# handling: repay_monthly_2\n"
            "# amount: 200.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,230.00,0.00,130.00\n"
            "Aug,230.00,0.00,360.00\n"
            "Sep,130.00,0.00,490.00\n"
            "Oct,130.00,0.00,620.00\n"
            "Nov,130.00,0.00,750.00\n"
            "Dec,130.00,0.00,880.00\n"
            "Jan,130.00,0.00,1010.00\n"
            "Feb,130.00,0.00,1140.00\n"
            "Mar,130.00,0.00,1270.00\n"
            "Apr,130.00,0.00,1400.00\n"
            "May,130.00,0.00,1530.00\n"
            "Jun,130.00,1560.00,100.00\n"
        )
        out_pos_over, code_pos_over = check_text(positive_low_over_declared)
        self.assertEqual(code_pos_over, 1)
        self.assertIn(
            "shortage-rule header: deficiency amount 200.00 does not match negative starting balance -100.00\n",
            out_pos_over,
        )

        positive_start = (
            "# starting_balance: 400.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: deficiency\n"
            "# handling: none\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,130.00,500.00,30.00\n"
            "Aug,130.00,0.00,160.00\n"
            "Sep,130.00,360.00,-70.00\n"
            "Oct,130.00,0.00,60.00\n"
            "Nov,130.00,0.00,190.00\n"
            "Dec,130.00,700.00,-380.00\n"
            "Jan,130.00,0.00,-250.00\n"
            "Feb,130.00,0.00,-120.00\n"
            "Mar,130.00,0.00,10.00\n"
            "Apr,130.00,0.00,140.00\n"
            "May,130.00,0.00,270.00\n"
            "Jun,130.00,0.00,400.00\n"
        )
        out_pos, code_pos = check_text(positive_start)
        self.assertEqual(code_pos, 1)
        self.assertIn("cushion-cap row 6: negative-low -380.00\n", out_pos)

    def test_repaying_deficiency_negative_actual_balance_passes(self) -> None:
        repaying_2m = (
            "# starting_balance: -100.00\n"
            "# monthly_escrow_payment: 180.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: deficiency\n"
            "# handling: repay_monthly_2\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,180.00,500.00,-420.00\n"
            "Aug,180.00,0.00,-240.00\n"
            "Sep,130.00,360.00,-470.00\n"
            "Oct,130.00,0.00,-340.00\n"
            "Nov,130.00,0.00,-210.00\n"
            "Dec,130.00,700.00,-780.00\n"
            "Jan,130.00,0.00,-650.00\n"
            "Feb,130.00,0.00,-520.00\n"
            "Mar,130.00,0.00,-390.00\n"
            "Apr,130.00,0.00,-260.00\n"
            "May,130.00,0.00,-130.00\n"
            "Jun,130.00,0.00,0.00\n"
        )
        out_2m, code_2m = check_text(repaying_2m)
        self.assertEqual(code_2m, 0, out_2m)
        self.assertTrue(out_2m.endswith(ZERO), out_2m)

        repaying_30d = (
            "# starting_balance: -100.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: deficiency\n"
            "# handling: repay_30_days\n"
            "# amount: 100.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,230.00,500.00,-370.00\n"
            "Aug,130.00,0.00,-240.00\n"
            "Sep,130.00,360.00,-470.00\n"
            "Oct,130.00,0.00,-340.00\n"
            "Nov,130.00,0.00,-210.00\n"
            "Dec,130.00,700.00,-780.00\n"
            "Jan,130.00,0.00,-650.00\n"
            "Feb,130.00,0.00,-520.00\n"
            "Mar,130.00,0.00,-390.00\n"
            "Apr,130.00,0.00,-260.00\n"
            "May,130.00,0.00,-130.00\n"
            "Jun,130.00,0.00,0.00\n"
        )
        out_30d, code_30d = check_text(repaying_30d)
        self.assertEqual(code_30d, 0, out_30d)
        self.assertTrue(out_30d.endswith(ZERO), out_30d)

    def test_payment_cap_with_repayment_rounds_up(self) -> None:
        sample = (SAMPLES / "shortage-12-months.csv").read_text(encoding="utf-8")
        ok = sample.replace("# monthly_escrow_payment: 140.84", "# monthly_escrow_payment: 140.85")
        self.assertEqual(check_text(ok)[1], 0)
        over = sample.replace("# monthly_escrow_payment: 140.84", "# monthly_escrow_payment: 140.86")
        out, code = check_text(over)
        self.assertEqual(code, 1)
        self.assertIn("payment-cap header: monthly payment 140.86 exceeds limit 140.84\n", out)

    def test_projected_payment_over_cap_detected_even_when_header_within_limit(self) -> None:
        over = (SAMPLES / "payment-over.csv").read_text(encoding="utf-8").replace(
            "# monthly_escrow_payment: 131.00",
            "# monthly_escrow_payment: 130.00",
        )
        out, code = check_text(over)
        self.assertEqual(code, 1)
        self.assertNotIn("payment-cap header:", out)
        self.assertIn("payment-cap row 1: projected payment 131.00 exceeds limit 130.00\n", out)
        self.assertIn("payment-cap=12 ", out)

    def test_projected_payment_repayment_window_and_post_window_cap(self) -> None:
        deficiency_rows = (
            "# starting_balance: 840.00\n"
            "# monthly_escrow_payment: 230.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: deficiency\n"
            "# handling: repay_monthly_2\n"
            "# amount: 200.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,230.00,500.00,570.00\n"
            "Aug,230.00,0.00,800.00\n"
            "Sep,130.00,360.00,570.00\n"
            "Oct,130.00,0.00,700.00\n"
            "Nov,130.00,0.00,830.00\n"
            "Dec,130.00,700.00,260.00\n"
            "Jan,130.00,0.00,390.00\n"
            "Feb,130.00,0.00,520.00\n"
            "Mar,130.00,0.00,650.00\n"
            "Apr,130.00,0.00,780.00\n"
            "May,130.00,0.00,910.00\n"
            "Jun,130.00,0.00,1040.00\n"
        )
        out, code = check_text(deficiency_rows)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.endswith(ZERO), out)

        extra_month = deficiency_rows.replace("Sep,130.00,360.00,570.00", "Sep,230.00,360.00,670.00")
        out_over, code_over = check_text(extra_month)
        self.assertEqual(code_over, 1)
        self.assertIn("payment-cap row 3: projected payment 230.00 exceeds limit 130.00\n", out_over)
        self.assertIn("payment-cap=1 ", out_over)

    def test_projected_payment_repay_30_days_allowed_in_first_row_only(self) -> None:
        repay_row1 = (
            "# starting_balance: 910.01\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: yes\n"
            "# analysis_result: shortage\n"
            "# handling: repay_30_days\n"
            "# amount: 129.99\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,259.99,500.00,670.00\n"
            "Aug,130.00,0.00,800.00\n"
            "Sep,130.00,360.00,570.00\n"
            "Oct,130.00,0.00,700.00\n"
            "Nov,130.00,0.00,830.00\n"
            "Dec,130.00,700.00,260.00\n"
            "Jan,130.00,0.00,390.00\n"
            "Feb,130.00,0.00,520.00\n"
            "Mar,130.00,0.00,650.00\n"
            "Apr,130.00,0.00,780.00\n"
            "May,130.00,0.00,910.00\n"
            "Jun,130.00,0.00,1040.00\n"
        )
        out, code = check_text(repay_row1)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.endswith(ZERO), out)

        over_row1 = repay_row1.replace("Jul,259.99,500.00,670.00", "Jul,260.01,500.00,670.02")
        out_over1, code_over1 = check_text(over_row1)
        self.assertEqual(code_over1, 1)
        self.assertIn("payment-cap row 1: projected payment 260.01 exceeds limit 259.99\n", out_over1)

        over_row2 = repay_row1.replace("Aug,130.00,0.00,800.00", "Aug,259.99,0.00,929.99")
        out_over2, code_over2 = check_text(over_row2)
        self.assertEqual(code_over2, 1)
        self.assertIn("payment-cap row 2: projected payment 259.99 exceeds limit 130.00\n", out_over2)

        not_current_deficiency = (
            "# starting_balance: 840.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: no\n"
            "# analysis_result: deficiency\n"
            "# handling: repay_30_days\n"
            "# amount: 200.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,330.00,500.00,670.00\n"
            "Aug,130.00,0.00,800.00\n"
            "Sep,130.00,360.00,570.00\n"
            "Oct,130.00,0.00,700.00\n"
            "Nov,130.00,0.00,830.00\n"
            "Dec,130.00,700.00,260.00\n"
            "Jan,130.00,0.00,390.00\n"
            "Feb,130.00,0.00,520.00\n"
            "Mar,130.00,0.00,650.00\n"
            "Apr,130.00,0.00,780.00\n"
            "May,130.00,0.00,910.00\n"
            "Jun,130.00,0.00,1040.00\n"
        )
        out_nc, code_nc = check_text(not_current_deficiency)
        self.assertEqual(code_nc, 0, out_nc)
        self.assertTrue(out_nc.endswith(ZERO), out_nc)

    def test_projected_payment_not_current_deficiency_lump_sum_allowed_in_first_row_only(self) -> None:
        lump_sum_row1 = (
            "# starting_balance: 840.00\n"
            "# monthly_escrow_payment: 130.00\n"
            "# borrower_current: no\n"
            "# analysis_result: deficiency\n"
            "# handling: lump_sum\n"
            "# amount: 200.00\n"
            "month,payment,disbursement,stated_balance\n"
            "Jul,330.00,500.00,670.00\n"
            "Aug,130.00,0.00,800.00\n"
            "Sep,130.00,360.00,570.00\n"
            "Oct,130.00,0.00,700.00\n"
            "Nov,130.00,0.00,830.00\n"
            "Dec,130.00,700.00,260.00\n"
            "Jan,130.00,0.00,390.00\n"
            "Feb,130.00,0.00,520.00\n"
            "Mar,130.00,0.00,650.00\n"
            "Apr,130.00,0.00,780.00\n"
            "May,130.00,0.00,910.00\n"
            "Jun,130.00,0.00,1040.00\n"
        )
        out, code = check_text(lump_sum_row1)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.endswith(ZERO), out)

        over_row1 = lump_sum_row1.replace("Jul,330.00,500.00,670.00", "Jul,330.02,500.00,670.02")
        out_over1, code_over1 = check_text(over_row1)
        self.assertEqual(code_over1, 1)
        self.assertIn("payment-cap row 1: projected payment 330.02 exceeds limit 330.00\n", out_over1)

        over_row2 = lump_sum_row1.replace("Aug,130.00,0.00,800.00", "Aug,330.00,0.00,1000.00")
        out_over2, code_over2 = check_text(over_row2)
        self.assertEqual(code_over2, 1)
        self.assertIn("payment-cap row 2: projected payment 330.00 exceeds limit 130.00\n", out_over2)

        current_lump = lump_sum_row1.replace("# borrower_current: no", "# borrower_current: yes")
        out_cur, code_cur = check_text(current_lump)
        self.assertEqual(code_cur, 1)
        self.assertIn("payment-cap row 1: projected payment 330.00 exceeds limit 130.00\n", out_cur)
        self.assertIn("shortage-rule header: handling lump_sum not allowed for a deficiency", out_cur)

        shortage_lump = lump_sum_row1.replace("# analysis_result: deficiency", "# analysis_result: shortage")
        out_sh, code_sh = check_text(shortage_lump)
        self.assertEqual(code_sh, 1)
        self.assertIn("payment-cap row 1: projected payment 330.00 exceeds limit 130.00\n", out_sh)
        self.assertIn("shortage-rule header: handling lump_sum not allowed for a shortage", out_sh)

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
