# Shipped Sales Metrics & Analysis Rules

## Core Shipped Sales Rule
- Always group orders by the `ORDERDATE` calendar month (`YYYY-MM`).
- Only include rows where `STATUS` equals `Shipped` (case-insensitive).
- Exclude orders with `Cancelled`, `On Hold`, `Disputed`, or `In Process` status from revenue totals, while noting excluded non-shipped orders when relevant.
- Sum the numeric `SALES` column for each group.

## Tool Selection Rules
1. **Product-Line Comparison (`product_line_comparison`)**
   - Use when the user asks which product line lost or gained the most shipped sales, or asks to compare product lines between two months (e.g., September vs. October 2025).
   - Calculate per-product-line shipped totals for the start month and end month, compute the dollar change (`end - start`) and percentage change, and highlight the product line with the largest decline.
2. **Monthly Trend (`monthly_trend`)**
   - Use when the user asks for sales over time, a monthly trend, or month-by-month performance across available months (optionally filtered to a single `PRODUCTLINE`).
   - Group shipped sales by `YYYY-MM` chronologically and compute month-over-month changes.

## Missing Data & Unsupported Metric Rules
- If the user asks for a metric whose column is missing from the CSV (for example, `profit`, `cost`, `margin`, or `COGS` when only `SALES` is exported), do **not** guess or invent numbers. Explain clearly that the export lacks a cost/profit column and list the columns required.
- If the user requests a month or product line that does not exist in the uploaded CSV, state which months or product lines are actually available in the export.
