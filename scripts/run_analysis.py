"""Run every business question in sql/03_analysis_queries.sql and write:

  docs/analysis_results.md  - each question with its result table
  docs/key_findings.md      - headline insights + recommendations (numbers
                              computed from YOUR data, ready for README/resume)
"""
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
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


def _to_markdown(df: pd.DataFrame) -> str:
    """Markdown table with thousands separators and no scientific notation.

    Each numeric column keeps the fewest decimals (0-2) that show its values exactly.
    """
    out, align = df.copy(), []
    for col in out.columns:
        s = out[col]
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            vals = s.dropna().astype(float)
            dec = next((d for d in (0, 1) if np.allclose(vals, vals.round(d))), 2)
            out[col] = [("" if pd.isna(v) else f"{v:,.{dec}f}") for v in s]
            align.append("right")
        else:
            out[col] = s.astype(object).where(s.notna(), "")
            align.append("left")
    return out.to_markdown(index=False, colalign=align, disable_numparse=True)


def run_all(engine) -> dict[str, pd.DataFrame]:
    results = {}
    lines = ["# SQL Analysis Results", "",
             f"_Generated {datetime.now():%Y-%m-%d %H:%M} by `scripts/run_analysis.py` "
             "from `sql/03_analysis_queries.sql`._", ""]
    with engine.connect() as conn:
        for qid, question, sql in parse_queries(SQL_DIR / "03_analysis_queries.sql"):
            df = pd.read_sql(text(sql), conn)
            results[qid] = df
            lines += [f"## {qid}. {question}", "", _to_markdown(df), ""]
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

    # States with the highest late % (Q05 is ranked by late_pct, orders >= 100)
    q5 = r["Q05"]
    worst = q5.head(2)
    worst_names = " and ".join(worst["customer_state"])

    # 1. Growth: ramp-up from the first full month, then the latest year's monthly range
    m = r["Q02"]
    years = sorted(m["year_month"].str[:4].unique())
    if len(years) >= 2:
        first = m.iloc[0]
        ly = m[m["year_month"].str.startswith(years[-1])]
        avg_ly = ly["revenue"].mean()
        findings.append((
            f"Revenue scaled roughly **{avg_ly / first.revenue:.0f}x** during {years[0]} "
            f"(from **R$ {first.revenue / 1e3:,.0f}k** in {first.year_month} to an average of "
            f"**R$ {avg_ly / 1e6:.2f}M** per month in {years[-1]}), then plateaued at about "
            f"**R$ {ly.revenue.min() / 1e6:.2f}–{ly.revenue.max() / 1e6:.2f}M** per month through {years[-1]} "
            f"({ly.year_month.iloc[0]} to {ly.year_month.iloc[-1]}).",
            "Growth now has to come from retention and conversion, not acquisition alone."))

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

    # 3. Repeat purchase (repeat = valid orders on >= 2 different purchase dates)
    q9 = r["Q09"].iloc[0]
    findings.append((
        f"Only **{_f(q9.repeat_rate_pct, 2)}%** of customers came back to buy on a different day; repeat buyers bring "
        f"**{_f(q9.repeat_revenue_pct)}%** of revenue. Counting orders instead would overstate this: "
        f"**{_f(q9.split_basket_pct)}%** of customers with 2+ orders placed them all on the same day (split baskets).",
        "Retention is the biggest untapped lever: launch a post-delivery win-back flow "
        "(e.g. a second-purchase coupon at day 30) and target the 'At Risk (High Value)' RFM segment first."))

    # 4. Seller concentration
    q12 = r["Q12"]
    top = q12.loc[q12.seller_quintile == 1, "item_revenue_share_pct"]
    if not top.empty:
        findings.append((
            f"The top 20% of sellers generate **{_f(top.iloc[0])}%** of item revenue (item prices, excluding freight).",
            "Create a key-account programme for top sellers (SLA monitoring, faster payouts), "
            "and onboard the long tail with logistics support to reduce dependence."))

    # 5. Category concentration
    q3 = r["Q03"]
    if len(q3) >= 3:
        names = ", ".join(q3["category"].head(3).str.replace("_", " "))
        share = q3["item_revenue_share_pct"].head(3).sum()
        findings.append((
            f"The top 3 categories ({names}) make up **{_f(share)}%** of item revenue.",
            "Prioritise inventory, seller recruitment and campaigns in these categories; "
            "use them as anchors for cross-sell bundles."))

    # 6. Geography: concentration + where orders are late (not just slow)
    q4 = r["Q04"]
    if not q4.empty and not worst.empty:
        st = q4.iloc[0]
        with engine.connect() as conn:
            ss = pd.read_sql(text(
                "SELECT customer_state, late_pct, avg_delivery_days, avg_review "
                "FROM mart.v_state_summary WHERE orders >= 100"), conn)
        big = ss[ss.customer_state == st.customer_state]
        late_txt = " and ".join(
            f"**{w.customer_state}** (**{_f(w.late_pct)}%** late, **{_f(w.avg_review, 2)}★**)"
            for w in worst.itertuples())
        fact = (f"**{st.customer_state}** accounts for **{_f(st.order_share_pct)}%** of orders. "
                f"Late deliveries are most common in {late_txt}"
                + (f", vs **{_f(big.late_pct.iloc[0])}%** in {st.customer_state}." if not big.empty else "."))
        slow = ss.sort_values("avg_delivery_days", ascending=False).iloc[0]
        national_late = 100 - float(k.on_time_delivery_pct)
        if slow.late_pct < national_late:
            fact += (f" **{slow.customer_state}** has the slowest deliveries (**{_f(slow.avg_delivery_days)} days**) "
                     f"but is rarely late (**{_f(slow.late_pct)}%**) because its delivery estimates are generous.")
        findings.append((
            fact,
            f"Focus logistics fixes (carrier review, regional fulfilment partners) on {worst_names}, "
            "where orders most often miss their estimate."))

    # 7. Padded delivery estimates
    med = k.get("median_delay_days")
    if med is not None and pd.notna(med) and med < 0:
        findings.append((
            f"The median delivered order arrives **{_f(-med, 0)} days before** its estimated date, "
            "so delivery estimates are padded.",
            "Tighten estimates where delivery is reliable, and keep buffers only in high-late states "
            f"such as {worst_names}."))

    # 8. Payments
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
