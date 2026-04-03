"""
Pareto analysis of UCC expiration dates for FULLY ENRICHED loans only.
"""

import json
from datetime import datetime
from collections import defaultdict

# Load both years
with open('enriched_loans_geocoding_2017_20260322_085506.json', 'r') as f:
    data_2017 = json.load(f)

with open('enriched_loans_geocoding_2018_20260322_091746.json', 'r') as f:
    data_2018 = json.load(f)

all_loans = data_2017.get('loans', []) + data_2018.get('loans', [])

# Filter for FULLY ENRICHED loans (all 4 stages present)
fully_enriched_loans = [
    loan for loan in all_loans
    if loan.get('ucc_filings') and
       loan.get('sunbiz_data') and
       loan.get('skip_trace_data') and
       loan.get('geocoding_data')
]

print("="*70)
print("UCC EXPIRATION PARETO ANALYSIS")
print("FULLY ENRICHED LOANS ONLY (All 4 Stages)")
print("="*70)
print(f"\nTotal loans analyzed: {len(fully_enriched_loans)}")

# Extract expiration dates from UCC filings
expiration_counts = defaultdict(int)

for loan in fully_enriched_loans:
    ucc_filings = loan.get('ucc_filings', {})

    for borrower, filings in ucc_filings.items():
        if isinstance(filings, list):
            for filing in filings:
                expires = filing.get('Expires')
                if expires and expires != 'N/A':
                    try:
                        # Parse to YYYY-MM format
                        date_obj = datetime.strptime(expires, "%m/%d/%Y")
                        month_year = date_obj.strftime("%Y-%m")
                        expiration_counts[month_year] += 1
                    except ValueError:
                        continue

# Sort by month/year
sorted_expirations = sorted(expiration_counts.items())

# Calculate cumulative
total_expirations = sum(expiration_counts.values())
cumulative = 0
pareto_data = []

for month_year, count in sorted_expirations:
    cumulative += count
    cumulative_pct = (cumulative / total_expirations) * 100
    pareto_data.append({
        'month': month_year,
        'count': count,
        'cumulative': cumulative,
        'cumulative_pct': cumulative_pct
    })

print(f"Total UCC filing expirations: {total_expirations:,}")
print(f"\nExpiration date range: {sorted_expirations[0][0]} to {sorted_expirations[-1][0]}")

# Find 80% threshold
threshold_80 = None
for item in pareto_data:
    if item['cumulative_pct'] >= 80.0 and threshold_80 is None:
        threshold_80 = item['month']

print(f"80% threshold reached at: {threshold_80}")

# Print Pareto table
print("\n" + "="*70)
print("PARETO TABLE: UCC EXPIRATIONS BY MONTH")
print("="*70)
print(f"{'Expiration Month':<20} {'Count':>8} {'Cumulative':>12} {'Cum %':>10}  {'Pareto'}")
print("-"*70)

for item in pareto_data:
    marker = "<<<" if item['cumulative_pct'] <= 80.0 else ""
    print(f"{item['month']:<20} {item['count']:>8,} {item['cumulative']:>12,} {item['cumulative_pct']:>9.1f}%  {marker}")

# Top 10 expiration months
print("\n" + "="*70)
print("TOP 10 EXPIRATION MONTHS")
print("="*70)

top_10 = sorted(expiration_counts.items(), key=lambda x: x[1], reverse=True)[:10]
for i, (month, count) in enumerate(top_10, 1):
    print(f"{i:>2}. {month}: {count:>4} UCC filing expirations")

print("\n" + "="*70)
print(f"Analysis complete for {len(fully_enriched_loans):,} fully enriched loans")
print("="*70)
