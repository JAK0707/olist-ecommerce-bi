# Tableau Dashboard Build Guide

Tableau Public can't connect to PostgreSQL, so the pipeline exports the mart views to `tableau/exports/*.csv`. Build the three dashboards from those files.

> Tableau renames columns when it reads a CSV (`order_value` → **Order Value**). The field names below use Tableau's version.

## 0. Setup (5 min)

1. Install **Tableau Public** (free desktop app) and sign in.
2. **Connect → Text file** and add each CSV as its **own data source**:
   `orders.csv`, `monthly_kpis.csv`, `category_performance.csv`, `customer_rfm.csv`, `cohort_retention.csv`, `state_summary.csv`, `seller_performance.csv`
3. In the `orders` data source, add a **data source filter**: `Is Valid Order = 1`. This matches the SQL revenue rule.
4. Check data types. **Purchase Date** should be a date. **Customer State** should have the geographic role *State/Province*. Change **Month Number** and **Late Flag** to *Number (whole)*.
5. In `orders`, create the field **Country** = `"Brazil"` and give it the geographic role *Country/Region*. Tableau needs this to place Brazilian states on the map.

### Calculated fields (in the `orders` data source)

| Name | Formula |
|---|---|
| Revenue | `SUM([Order Value])` |
| Orders | `COUNTD([Order Id])` |
| Customers | `COUNTD([Customer Unique Id])` |
| AOV | `SUM([Order Value]) / COUNTD([Order Id])` |
| Avg Review | `AVG([Review Score])` |
| On-time % | `1 - AVG([Late Flag])` (format as percentage) |
| % Low Reviews | `AVG([Low Review Flag])` (format as percentage) |
| Delivery Status | `IF ISNULL([Late Flag]) THEN "Not delivered" ELSEIF [Late Flag] = 1 THEN "Late" ELSE "On time" END` |
| Delay Bucket | see below |

```
IF ISNULL([Delay Days]) THEN NULL
ELSEIF [Delay Days] <= -10 THEN "1. 10+ days early"
ELSEIF [Delay Days] <= 0   THEN "2. 0-9 days early"
ELSEIF [Delay Days] <= 3   THEN "3. 1-3 days late"
ELSEIF [Delay Days] <= 7   THEN "4. 4-7 days late"
ELSE "5. 8+ days late" END
```

---

## Dashboard 1: Executive Overview

**Question it answers:** How is the business doing, and where does revenue come from?

| Sheet | Build |
|---|---|
| **KPI cards** (one sheet each) | Put **Revenue**, **Orders**, **AOV**, **Avg Review** or **On-time %** on *Text*. Use a big font (28–36 pt) and a small grey label. |
| **Revenue trend** | Columns: `MONTH(Purchase Date)` (continuous). Rows: **Revenue** as a line. Add **Orders** on a dual axis as bars. Filter Purchase Date to Jan 2017 – Aug 2018, because the edge months are tiny (`monthly_kpis.Is Low Volume Month`). |
| **Sales map** | Double-click **Country**, then **Customer State**. Put **Revenue** on Color and **Orders** on Size. Mark type: *Map*. |
| **Top 10 categories** | Data source `category_performance`. Rows: **Category**, sorted by **Item Revenue**, descending. Columns: **Item Revenue**. Add **Item Revenue Rank** ≤ 10 as a filter and **Item Revenue Share Pct** as a label. Item revenue = item prices, excluding freight. |

**Filters** (set to *Apply to all worksheets using this data source*): `YEAR(Purchase Date)`, **Customer State**, **Payment Type**.

**Title tip:** use the insight as the title, e.g. *"Revenue scaled ~8x in 2017, then plateaued; SP drives 42% of orders"*.

---

## Dashboard 2: Customer Insights

**Question it answers:** Who are our customers, and do they come back?

| Sheet | Build |
|---|---|
| **RFM segments** | Data source `customer_rfm`. Rows: **Segment**. Columns: `COUNT(Customer Unique Id)`. Add a second bar for `SUM(Monetary)` (side-by-side, or a treemap with Size = Monetary, Color = Segment). |
| **Repeat-rate KPI** | In `customer_rfm` create `SUM(IF [Frequency] > 1 THEN 1 ELSE 0 END) / COUNT([Customer Unique Id])`. Show it as a big number. **Frequency** counts distinct purchase dates, so same-day split baskets don't count as repeats (**Order Count** has the raw number of orders). |
| **Cohort retention heatmap** | Data source `cohort_retention`. Rows: **Cohort Month** (discrete). Columns: **Month Number** (discrete). Filters: Month Number 1–12, Cohort Size ≥ 100, **Is Complete** = True (hides months the data doesn't fully cover; months with no returning customers show 0). Color: `AVG(Retention Pct)` with a sequential palette. Label: Retention Pct. Mark type: *Square*. |
| **Payment mix** | Data source `orders`. Rows: **Payment Type**. Columns: **Orders**. Color: `AVG(Payment Installments)`. |
| **Shopping by weekday** | Columns: **Day Name**, sorted by Day Of Week. Rows: **Orders**. |

**Action:** make the RFM segment bar a **filter action** for the other sheets that use `customer_rfm`.

---

## Dashboard 3: Operations & Delivery

**Question it answers:** Where is delivery failing, and what does it cost us in satisfaction?

| Sheet | Build |
|---|---|
| **Review vs delay** | Data source `orders`. Columns: **Delay Bucket**. Rows: **Avg Review**. Color: Delay Bucket, green to red. Exclude Null. This is the most persuasive chart in the project. |
| **Late vs on-time** | Rows: **Delivery Status** (exclude *Not delivered*). Columns: **Avg Review** and **% Low Reviews**, side by side. |
| **Delivery by state** | Data source `state_summary`. Rows: **Customer State**, sorted by **Late Pct**. Columns: **Late Pct**. Color: **Avg Review**. Add **Avg Delivery Days** to the tooltip. Filter Orders ≥ 100. Slow is not the same as late: AM is the slowest state but rarely late. |
| **Seller leaderboard** | Data source `seller_performance`. Filter: Orders ≥ 20 and Item Revenue Rank ≤ 20. Rows: **Item Revenue Rank**, **Seller Id**, **Seller State**. Measures: **Item Revenue**, **Orders**, **Avg Review**, **Late Pct**. Use a highlight table on Late Pct. |
| **Seller quality scatter** | Columns: **Late Pct**. Rows: **Avg Review**. Size: **Item Revenue**. Filter Orders ≥ 20. Add a reference line at the average on each axis, which splits the sellers into 4 quadrants. |

---

## Polish checklist

- [ ] One consistent colour palette. Red should only mean "bad" (late, low reviews).
- [ ] Every title states an insight, not just a chart name.
- [ ] Tooltips are cleaned up (remove "AGG(...)", add units such as R$ and days).
- [ ] Dashboard size: *Fixed 1200 × 800* so it looks the same on Tableau Public.
- [ ] Add a small text box with data source and date range.
- [ ] **File → Save to Tableau Public**, then copy the link into the README and your resume.
- [ ] Take screenshots, save them in `docs/`, and embed them in the README.
