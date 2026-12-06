"""Escrow projection reader and the five Regulation X 1024.17 rule checks."""
import re
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Dict, List, NamedTuple, Optional, Tuple

CHECK_IDS = (
    "trial-balance",
    "cushion-cap",
    "payment-cap",
    "surplus-rule",
    "shortage-rule",
    "surplus-not-current",
)
WARNING_IDS = ("surplus-not-current",)
CENT = Decimal("0.01")
TOLERANCE = Decimal("0.01")
SURPLUS_REFUND_AT = Decimal("50.00")
COLUMNS = "month,payment,disbursement,stated_balance"
ROWS = 12

UNSIGNED = re.compile(r"[0-9]{1,9}(\.[0-9]{1,2})?")
SIGNED = re.compile(r"-?[0-9]{1,9}(\.[0-9]{1,2})?")
HEADER = re.compile(r"#\s*([a-z_]+):\s*(.*?)\s*")
MONTHLY = re.compile(r"repay_monthly_([1-9][0-9]{0,2})")

KEYS = (
    "annual_disbursements", "starting_balance", "monthly_escrow_payment",
    "cushion_cap", "borrower_current", "analysis_result", "amount", "handling",
)
REQUIRED = (
    "starting_balance", "monthly_escrow_payment", "borrower_current",
    "analysis_result", "handling",
)
RESULTS = ("surplus", "shortage", "deficiency", "none")
FIXED_HANDLING = ("refund_30_days", "credit_next_year", "none", "repay_30_days", "lump_sum")


class InputError(Exception):
    """Malformed input: one `error:` line, exit 2."""


class Row(NamedTuple):
    line: int
    month: str
    payment: Decimal
    disbursement: Decimal
    stated: Decimal


class Projection(NamedTuple):
    starting_balance: Decimal
    monthly_payment: Decimal
    annual: Decimal
    cushion_cap: Optional[Decimal]
    current: bool
    result: str
    amount: Decimal
    handling: str
    rows: List[Row]


class Finding(NamedTuple):
    check_id: str
    where: str
    message: str


def money(text: str, line: int, signed: bool) -> Decimal:
    pattern = SIGNED if signed else UNSIGNED
    if not pattern.fullmatch(text):
        raise InputError("line %d: bad money value" % line)
    return Decimal(text)


def show(value: Decimal) -> str:
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def months_of(handling: str) -> Optional[int]:
    match = MONTHLY.fullmatch(handling)
    return int(match.group(1)) if match else None


def parse(text: str) -> Projection:
    if text.startswith("\ufeff"):
        text = text[1:]
    header: Dict[str, Tuple[str, int]] = {}
    rows: List[Row] = []
    seen_columns = False
    for number, raw in enumerate(text.split("\n"), 1):
        line = raw[:-1] if raw.endswith("\r") else raw
        if line.strip() == "":
            continue
        if not seen_columns:
            if line.startswith("#"):
                match = HEADER.fullmatch(line)
                if not match:
                    raise InputError("line %d: bad header line" % number)
                key, value = match.group(1), match.group(2)
                if key not in KEYS:
                    raise InputError("line %d: unknown key" % number)
                if key in header:
                    raise InputError("line %d: duplicate key" % number)
                header[key] = (value, number)
                continue
            if line != COLUMNS:
                raise InputError("expected column header " + COLUMNS)
            seen_columns = True
            continue
        fields = line.split(",")
        if len(fields) != 4 or fields[0] == "":
            raise InputError("line %d: expected 4 fields" % number)
        rows.append(Row(
            number, fields[0],
            money(fields[1], number, False),
            money(fields[2], number, False),
            money(fields[3], number, True),
        ))
    if not seen_columns:
        raise InputError("expected column header " + COLUMNS)
    if len(rows) != ROWS:
        raise InputError("expected 12 data rows, found %d" % len(rows))
    for key in REQUIRED:
        if key not in header:
            raise InputError("missing key " + key)
    return build(header, rows)


def build(header: Dict[str, Tuple[str, int]], rows: List[Row]) -> Projection:
    def value(key: str) -> Tuple[str, int]:
        return header[key]

    def amount_of(key: str, signed: bool) -> Decimal:
        text, line = value(key)
        return money(text, line, signed)

    current_text, current_line = value("borrower_current")
    if current_text not in ("yes", "no"):
        raise InputError("line %d: bad value for borrower_current" % current_line)
    result, result_line = value("analysis_result")
    if result not in RESULTS:
        raise InputError("line %d: bad value for analysis_result" % result_line)
    handling, handling_line = value("handling")
    if handling not in FIXED_HANDLING and months_of(handling) is None:
        raise InputError("line %d: bad value for handling" % handling_line)
    if result == "none":
        amount = amount_of("amount", False) if "amount" in header else Decimal("0")
        if amount != 0:
            raise InputError("amount must be 0 when analysis_result is none")
        if handling != "none":
            raise InputError("handling must be none when analysis_result is none")
    else:
        if "amount" not in header:
            raise InputError("missing key amount")
        amount = amount_of("amount", False)
    annual = (
        amount_of("annual_disbursements", False)
        if "annual_disbursements" in header
        else sum((r.disbursement for r in rows), Decimal("0"))
    )
    cap = amount_of("cushion_cap", False) if "cushion_cap" in header else None
    return Projection(
        amount_of("starting_balance", True),
        amount_of("monthly_escrow_payment", False),
        annual, cap, current_text == "yes", result, amount, handling, rows,
    )


def check_trial_balance(p: Projection) -> List[Finding]:
    previous = p.starting_balance
    for i, row in enumerate(p.rows, 1):
        expected = previous + row.payment - row.disbursement
        if abs(row.stated - expected) > TOLERANCE:
            return [Finding(
                "trial-balance", "row %d" % i,
                "expected %s stated %s" % (show(expected), show(row.stated)),
            )]
        previous = row.stated
    return []


def lowest(p: Projection) -> Tuple[int, Decimal]:
    """Lowest recomputed month-end balance (first occurrence) and its row."""
    balance = p.starting_balance
    low_row, low = 0, Decimal("0")
    for i, row in enumerate(p.rows, 1):
        balance = balance + row.payment - row.disbursement
        if low_row == 0 or balance < low:
            low_row, low = i, balance
    return low_row, low


def zero_floor_start(p: Projection) -> Decimal:
    """Minimum starting balance for a zero-floor trial schedule (1024.17(d)(2)(i)(A)-(B))."""
    base = p.annual / 12
    balance = Decimal("0")
    low = Decimal("0")
    for row in p.rows:
        balance = balance + base - row.disbursement
        if balance < low:
            low = balance
    return -low


def allows_unpaid_adjustment(p: Projection) -> bool:
    if p.result not in ("shortage", "deficiency"):
        return False
    if p.result == "deficiency":
        if p.starting_balance >= 0:
            return False
        if abs(p.amount + p.starting_balance) > TOLERANCE:
            return False
    if p.handling == "none" or months_of(p.handling) is not None:
        return True
    if p.handling == "repay_30_days" and (
        p.amount < p.annual / 12 or (p.result == "deficiency" and not p.current)
    ):
        return True
    return p.result == "deficiency" and not p.current and p.handling == "lump_sum"


def collects_repayment(p: Projection) -> bool:
    months = months_of(p.handling)
    if months is not None:
        expected = p.annual / 12 + p.amount / months
        for i, row in enumerate(p.rows, 1):
            if i <= months and row.payment + TOLERANCE < expected:
                return False
        return True
    if p.handling == "repay_30_days" or (
        p.result == "deficiency" and not p.current and p.handling == "lump_sum"
    ):
        expected = p.annual / 12 + p.amount
        return bool(p.rows) and p.rows[0].payment + TOLERANCE >= expected
    return True


def target_lowest(p: Projection, credit_scheduled: bool = True) -> Tuple[int, Decimal]:
    """Lowest implied target balance after restoring unpaid shortage or deficiency."""
    months = months_of(p.handling)
    base = p.annual / 12
    offset = zero_floor_start(p) if p.result == "deficiency" else Decimal("0")
    balance = p.starting_balance
    actual_repaid = Decimal("0")
    low_row, low = 0, Decimal("0")
    for i, row in enumerate(p.rows, 1):
        balance = balance + row.payment - row.disbursement
        in_window = (
            (months is not None and i <= months)
            or (
                i == 1
                and (
                    p.handling == "repay_30_days"
                    or (p.result == "deficiency" and not p.current and p.handling == "lump_sum")
                )
            )
        )
        if in_window:
            extra = row.payment - base
            if extra > 0:
                actual_repaid = min(p.amount, actual_repaid + extra)
        repaid = actual_repaid
        if credit_scheduled and months is not None:
            scheduled = p.amount * min(i, months) / months
            repaid = min(p.amount, max(repaid, scheduled))
        target = balance + offset + (p.amount - repaid)
        if low_row == 0 or target < low:
            low_row, low = i, target
    return low_row, low


def cushion_limit(p: Projection) -> Decimal:
    sixth = p.annual / 6
    return sixth if p.cushion_cap is None else min(sixth, p.cushion_cap)


def check_cushion(p: Projection) -> List[Finding]:
    if allows_unpaid_adjustment(p):
        collected = collects_repayment(p)
        if not collected:
            actual_row, actual_low = lowest(p)
            if actual_low < -TOLERANCE:
                return [Finding("cushion-cap", "row %d" % actual_row, "negative-low %s" % show(actual_low))]
        row, low = target_lowest(p, credit_scheduled=collected)
    else:
        row, low = lowest(p)
    if low < -TOLERANCE:
        return [Finding("cushion-cap", "row %d" % row, "negative-low %s" % show(low))]
    limit = cushion_limit(p)
    if low - limit > TOLERANCE:
        return [Finding(
            "cushion-cap", "row %d" % row,
            "lowest balance %s exceeds cap %s" % (show(low), show(limit)),
        )]
    return []


def payment_limit(p: Projection) -> Decimal:
    limit = p.annual / 12
    months = months_of(p.handling)
    if months is not None and p.result in ("shortage", "deficiency"):
        limit += (p.amount / months).quantize(CENT, rounding=ROUND_CEILING)
    return limit


def row_payment_limit(p: Projection, row_number: int) -> Decimal:
    limit = p.annual / 12
    months = months_of(p.handling)
    if months is not None and p.result in ("shortage", "deficiency") and row_number <= months:
        limit += (p.amount / months).quantize(CENT, rounding=ROUND_CEILING)
    elif row_number == 1 and (
        (
            p.result in ("shortage", "deficiency")
            and p.handling == "repay_30_days"
            and p.amount < limit
        )
        or (
            p.result == "deficiency"
            and not p.current
            and p.handling in ("repay_30_days", "lump_sum")
        )
    ):
        limit += p.amount
    return limit


def check_payment(p: Projection) -> List[Finding]:
    findings: List[Finding] = []
    limit = payment_limit(p)
    if p.monthly_payment - limit > TOLERANCE:
        findings.append(Finding(
            "payment-cap", "header",
            "monthly payment %s exceeds limit %s" % (show(p.monthly_payment), show(limit)),
        ))
    for i, row in enumerate(p.rows, 1):
        row_limit = row_payment_limit(p, i)
        if row.payment - row_limit > TOLERANCE:
            findings.append(Finding(
                "payment-cap", "row %d" % i,
                "projected payment %s exceeds limit %s" % (show(row.payment), show(row_limit)),
            ))
    return findings


def check_surplus(p: Projection) -> List[Finding]:
    if p.result != "surplus":
        return []
    if not p.current:
        return [Finding(
            "surplus-not-current", "header",
            "borrower not current; the refund rule does not apply",
        )]
    if p.amount >= SURPLUS_REFUND_AT:
        allowed: Tuple[str, ...] = ("refund_30_days",)
    else:
        allowed = ("refund_30_days", "credit_next_year")
    if p.handling not in allowed:
        return [Finding(
            "surplus-rule", "header",
            "handling %s not allowed for a surplus of %s (allowed: %s)"
            % (p.handling, show(p.amount), " ".join(allowed)),
        )]
    return []


def check_shortage(p: Projection) -> List[Finding]:
    if p.result not in ("shortage", "deficiency"):
        return []
    findings: List[Finding] = []
    if (
        p.result == "deficiency"
        and p.starting_balance < 0
        and abs(p.amount + p.starting_balance) > TOLERANCE
    ):
        findings.append(Finding(
            "shortage-rule", "header",
            "deficiency amount %s does not match negative starting balance %s"
            % (show(p.amount), show(p.starting_balance)),
        ))
    if p.result == "deficiency" and not p.current:
        return findings
    one_month = p.annual / 12
    big = p.amount >= one_month
    least = 12 if p.result == "shortage" else 2
    months = months_of(p.handling)
    ok = p.handling == "none" or (months is not None and months >= least)
    if not big and p.handling == "repay_30_days":
        ok = True
    if ok:
        return findings
    size = "one month or more" if big else "under one month"
    allowed = "none repay_monthly_<n> n>=%d" % least
    if not big:
        allowed += " repay_30_days"
    findings.append(Finding(
        "shortage-rule", "header",
        "handling %s not allowed for a %s of %s, %s (allowed: %s)"
        % (p.handling, p.result, show(p.amount), size, allowed),
    ))
    return findings


def check(p: Projection) -> List[Finding]:
    return (
        check_trial_balance(p) + check_cushion(p) + check_payment(p)
        + check_surplus(p) + check_shortage(p)
    )


def render(p: Projection, findings: List[Finding]) -> Tuple[str, int]:
    counts = {check_id: 0 for check_id in CHECK_IDS}
    lines = []
    for f in findings:
        counts[f.check_id] += 1
        lines.append("%s %s: %s\n" % (f.check_id, f.where, f.message))
    lines.append(
        "cushion one-sixth=%s two-months=%s\n"
        % (show(p.annual / 6), show(p.monthly_payment * 2))
    )
    lines.append("summary " + " ".join("%s=%d" % (c, counts[c]) for c in CHECK_IDS) + "\n")
    code = 1 if any(counts[c] for c in CHECK_IDS if c not in WARNING_IDS) else 0
    return "".join(lines), code
