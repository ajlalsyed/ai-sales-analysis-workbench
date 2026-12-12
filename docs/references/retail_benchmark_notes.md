# Market Context & National Retail Benchmark Guidelines

## When to Run Web Search
- Only search the web when the user enables **Search the web** or explicitly requests public retail/market information (such as the U.S. Census Bureau Advance Monthly Retail Sales release).
- Keep web queries short, public, and non-confidential (never send customer details or raw private CSV rows to an external search API).
- Enforce the free-tier API budget: perform **at most one** web search per form submission.

## Separating External Context from Store Calculations
- Official national reports (e.g., `"U.S. Census advance monthly retail sales October 2025"`) provide broader economic context only.
- Display returned titles, clickable links, and short excerpts in a separate **Market context** panel.
- All charts, tables, and shipped-sales totals must remain strictly calculated from the hobby shop's uploaded CSV.
