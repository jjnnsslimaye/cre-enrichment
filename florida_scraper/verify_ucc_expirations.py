"""
Verify UCC expiration analysis was done on fully enriched population only.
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

print(f"Total loans in geocoded files: {len(all_loans)}")

# Filter for FULLY ENRICHED loans (all 4 stages present)
fully_enriched = [
    loan for loan in all_loans
    if loan.get('ucc_filings') and
       loan.get('sunbiz_data') and
       loan.get('skip_trace_data') and
       loan.get('geocoding_data')
]

print(f"Fully enriched loans (all 4 stages): {len(fully_enriched)}")

# Count UCC expirations from ONLY fully enriched loans
total_ucc_filings = 0
total_expirations = 0

for loan in fully_enriched:
    ucc_filings = loan.get('ucc_filings', {})
    for borrower, filings in ucc_filings.items():
        if isinstance(filings, list):
            for filing in filings:
                total_ucc_filings += 1
                expires = filing.get('Expires')
                if expires and expires != 'N/A':
                    total_expirations += 1

print(f"\nUCC Filing Statistics (Fully Enriched Loans Only):")
print(f"  Total UCC filings: {total_ucc_filings}")
print(f"  UCC filings with expiration dates: {total_expirations}")

# Now count ALL loans with UCC data (not just fully enriched)
loans_with_ucc = [loan for loan in all_loans if loan.get('ucc_filings')]
print(f"\nComparison:")
print(f"  Total loans with UCC data: {len(loans_with_ucc)}")
print(f"  Fully enriched loans: {len(fully_enriched)}")

total_ucc_all = 0
total_exp_all = 0

for loan in loans_with_ucc:
    ucc_filings = loan.get('ucc_filings', {})
    for borrower, filings in ucc_filings.items():
        if isinstance(filings, list):
            for filing in filings:
                total_ucc_all += 1
                expires = filing.get('Expires')
                if expires and expires != 'N/A':
                    total_exp_all += 1

print(f"\nUCC Filing Statistics (ALL loans with UCC data):")
print(f"  Total UCC filings: {total_ucc_all}")
print(f"  UCC filings with expiration dates: {total_exp_all}")

print(f"\n{'='*70}")
if total_expirations == 3448:
    print("✓ CONFIRMED: The 3,448 expirations are from FULLY ENRICHED loans only")
elif total_exp_all == 3448:
    print("✗ WARNING: The 3,448 expirations include ALL loans with UCC data")
    print(f"  Should be {total_expirations} expirations for fully enriched only")
else:
    print(f"? MISMATCH: Neither number matches 3,448")
    print(f"  Fully enriched: {total_expirations}")
    print(f"  All with UCC: {total_exp_all}")
