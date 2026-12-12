# Hobby Shop CSV Export Format

## Required Columns
Every uploaded CSV export must include the following four columns:
1. `ORDERDATE`: Order date in `YYYY-MM-DD` (or standard `MM/DD/YYYY`) format, used to extract the `YYYY-MM` reporting month.
2. `PRODUCTLINE`: Category name of the hobby product line (for example, `Classic Cars`, `Motorcycles`, `Vintage Cars`, `Planes`, `Ships`).
3. `SALES`: Gross order line sales amount in USD (numeric value without currency symbols, or formatted decimal).
4. `STATUS`: Fulfillment status of the order (`Shipped`, `Cancelled`, `On Hold`, `Resolved`, `Disputed`).

## Data Quality Checks
- Empty rows or malformed numeric `SALES` values should be flagged clearly.
- If any of the four required columns (`ORDERDATE`, `PRODUCTLINE`, `SALES`, `STATUS`) is absent, stop calculations and explain which column is missing from the uploaded file.
- Cost, unit price, and profit margin fields are **not** included in the standard sales export.
