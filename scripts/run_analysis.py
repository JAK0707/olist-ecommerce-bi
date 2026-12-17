"""Run every business question in sql/03_analysis_queries.sql and write:

  docs/analysis_results.md  - each question with its result table
  docs/key_findings.md      - headline insights + recommendations (numbers
                              computed from YOUR data, ready for README/resume)
"""
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DOCS_DIR, SQL_DIR, db_url  # noqa: E402

BLOCK_RE = re.compile(r"^-- @(Q\d+) \| (.+)$", re.MULTILINE)


def parse_queries(path: Path) -> list[tuple[str, str, str]]:
    sql = path.read_text(encoding="utf-8")
    marks = list(BLOCK_RE.finditer(sql))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(sql)
        out.append((m.group(1), m.group(2).strip(), sql[m.end():end].strip().rstrip(";")))
    return out


def run_all(engine) -> dict[str, pd.DataFrame]:
    results = {}
    lines = ["# SQL Analysis Results", "",
             f"_Generated {datetime.now():%Y-%m-%d %H:%M} by `scripts/run_analysis.py` "
             "from `sql/03_analysis_queries.sql`._", ""]
    with engine.connect() as conn:
        for qid, question, sql in parse_queries(SQL_DIR / "03_analysis_queries.sql"):
            df = pd.read_sql(text(sql), conn)
            results[qid] = df
            lines += [f"## {qid}. {question}", "", df.to_markdown(index=False), ""]
            print(f"  {qid} ok  ({len(df)} rows)  {question}")
    (DOCS_DIR / "analysis_results.md").write_text("\n".join(lines), encoding="utf-8")
    print("  wrote docs/analysis_results.md")
    return results


def _f(x, nd=1):
    return f"{float(x):,.{nd}f}"


def key_findings(engine, r: dict[str, pd.DataFrame]) -> None:
    out = ["# Key Findings & Recommendations", "",
           f"_Auto-generated {datetime.now():%Y-%m-%d %H:%M} from the warehouse. "
           "Every number below is computed from the data you loaded._", ""]

    k = r["Q01"].iloc[0]
    out += ["## Business at a glance", "",
            f"- **{int(k.total_orders):,}** valid orders from **{int(k.total_customers):,}** customers",
            f"- **R$ {int(k.total_revenue_brl):,}** revenue, average order value **R$ {_f(k.avg_order_value_brl, 2)}**",
            f"- Average review **{_f(k.avg_review_score, 2)} / 5**, on-time delivery **{_f(k.on_time_delivery_pct)}%**, "
            f"average delivery time **{_f(k.avg_delivery_days)} days**", ""]

    findings = []

    # 1. Growth: same calendar months, latest year vs the year before
    m = r["Q02"].copy()
    m["year"] = m["year_month"].str[:4]
    m["mon"] = m["year_month"].str[5:]
    years = sorted(m["year"].unique())
    if len(years) >= 2:
        y1, y0 = years[-1], years[-2]
        common = set(m.loc[m.year == y1, "mon"]) & set(m.loc[m.year == y0, "mon"])
        if common:
            r1 = m[(m.year == y1) & m.mon.isin(common)]["revenue"].sum()
            r0 = m[(m.year == y0) & m.mon.isin(common)]["revenue"].sum()
            g = 100 * (r1 - r0) / r0
            months = f"{min(common)}–{max(common)}"
            findings.append((
                f"Revenue grew **{_f(g)}%** year over year (months {months}, {y1} vs {y0}).",
                "Growth is volume-led; protect it by fixing delivery experience (below) before "
                "scaling marketing spend."))

    # 2. Late delivery vs review
    q6 = r["Q06"].set_index("delivery")
    if {"Late", "On time"} <= set(q6.index):
        late, ok = q6.loc["Late"], q6.loc["On time"]
        findings.append((
            f"Late orders average **{_f(late.avg_review, 2)}★** vs **{_f(ok.avg_review, 2)}★** on time "
            f"(**{_f(ok.avg_review - late.avg_review, 2)} points lower**); "
            f"**{_f(late.pct_1_or_2_star)}%** of late orders get a 1–2★ review vs "
            f"**{_f(ok.pct_1_or_2_star)}%** of on-time ones.",
            "Make on-time delivery a seller KPI, and send proactive delay notifications "
            "with a voucher when an order is predicted to miss its estimate."))

    # 3. Repeat purchase
    q9 = r["Q09"].iloc[0]
    findings.append((
        f"Only **{_f(q9.repeat_rate_pct, 2)}%** of customers placed a second order; repeat buyers bring "
        f"**{_f(q9.repeat_revenue_pct)}%** of revenue.",
        "Retention is the biggest untapped lever: launch a post-delivery win-back flow "
        "(e.g. a second-purchase coupon at day 30) and target the 'At Risk (High Value)' RFM segment first."))

    # 4. Seller concentration
    q12 = r["Q12"]
    top = q12.loc[q12.seller_quintile == 1, "revenue_share_pct"]
    if not top.empty:
        findings.append((
            f"The top 20% of sellers generate **{_f(top.iloc[0])}%** of revenue.",
            "Create a key-account programme for top sellers (SLA monitoring, faster payouts), "
            "and onboard the long tail with logistics support to reduce dependence."))

    # 5. Category concentration
    q3 = r["Q03"]
    if len(q3) >= 3:
        names = ", ".join(q3["category"].head(3).str.replace("_", " "))
        share = q3["revenue_share_pct"].head(3).sum()
        findings.append((
            f"The top 3 categories ({names}) make up **{_f(share)}%** of revenue.",
            "Prioritise inventory, seller recruitment and campaigns in these categories; "
            "use them as anchors for cross-sell bundles."))

    # 6. Geography: concentration + delivery gap
    q4, q5 = r["Q04"], r["Q05"]
    if not q4.empty and not q5.empty:
        st = q4.iloc[0]
        slow = q5.iloc[0]
        top_state_days = q5.loc[q5.customer_state == st.customer_state, "avg_delivery_days"]
        if top_state_days.empty:
            with engine.connect() as conn:
                top_state_days = pd.read_sql(text(
                    "SELECT avg_delivery_days FROM mart.v_state_summary WHERE customer_state = :s"),
                    conn, params={"s": st.customer_state})["avg_delivery_days"]
        findings.append((
            f"**{st.customer_state}** accounts for **{_f(st.order_share_pct)}%** of orders. Customers in "
            f"**{slow.customer_state}** wait **{_f(slow.avg_delivery_days)} days** on average"
            + (f" vs **{_f(top_state_days.iloc[0])} days** in {st.customer_state}." if not top_state_days.empty else "."),
            "Open or partner with regional fulfilment hubs for the slowest states, and set "
            "realistic delivery estimates there to avoid 'late' perception."))

    # 7. Payments
    q13 = r["Q13"]
    cc = q13[q13.payment_type == "credit_card"]
    if not cc.empty:
        c = cc.iloc[0]
        findings.append((
            f"Credit card pays for **{_f(c.pct_orders)}%** of orders; **{_f(c.pct_multi_installment)}%** of "
            f"card orders use instalments (avg **{_f(c.avg_installments)}**).",
            "Highlight interest-free instalment offers on high-ticket categories to lift AOV."))

    out += ["## Findings", ""]
    for i, (fact, action) in enumerate(findings, 1):
        out += [f"**{i}.** {fact}", "", f"   - _Recommendation:_ {action}", ""]

    (DOCS_DIR / "key_findings.md").write_text("\n".join(out), encoding="utf-8")
    print("  wrote docs/key_findings.md")


def main(engine=None):
    engine = engine or create_engine(db_url())
    results = run_all(engine)
    key_findings(engine, results)


if __name__ == "__main__":
    main()
