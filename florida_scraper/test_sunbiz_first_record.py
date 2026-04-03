"""Test Sunbiz enrichment on first record with UCC data."""
import json
import logging
from enrichment.filters import HasUCCFilter
from enrichment.sunbiz_lookup import SunbizLookup

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Load enriched data
INPUT_FILE = 'enriched_loans_2017_20260317_224454.json'

print("="*70)
print("LOADING ENRICHED 2017 DATA")
print("="*70)

with open(INPUT_FILE, 'r') as f:
    data = json.load(f)

loans = data.get('loans', [])
print(f"Loaded {len(loans):,} loans\n")

# Find first record with UCC data
print("="*70)
print("FINDING FIRST RECORD WITH UCC DATA")
print("="*70)

ucc_filter = HasUCCFilter()
first_with_ucc = None

for i, loan in enumerate(loans):
    filtered = ucc_filter.process(loan)
    if filtered is not None:
        first_with_ucc = filtered
        print(f"\n✓ Found first record with UCC at index {i}")
        print(f"  Doc Number: {loan.get('doc_number')}")
        print(f"  Borrowers: {loan.get('borrowers')}")
        print(f"  Loan Amount: ${loan.get('loan_amount'):,.0f}")

        # Show UCC data
        ucc_filings = loan.get('ucc_filings', {})
        print(f"\n  UCC Filings:")
        for borrower, filings in ucc_filings.items():
            if filings:
                print(f"    {borrower}: {len(filings)} filing(s)")
        break

if not first_with_ucc:
    print("\n✗ No records with UCC data found!")
    exit(1)

# Run Sunbiz enrichment
print("\n" + "="*70)
print("RUNNING SUNBIZ ENRICHMENT")
print("="*70)

sunbiz = SunbizLookup(config={'headless': False})

try:
    enriched = sunbiz.process(first_with_ucc)

    print("\n" + "="*70)
    print("ENRICHED RESULT")
    print("="*70)

    # Show original fields
    print(f"\nOriginal Loan Data:")
    print(f"  Doc Number: {enriched.get('doc_number')}")
    print(f"  Borrowers: {enriched.get('borrowers')}")
    print(f"  Loan Amount: ${enriched.get('loan_amount'):,.0f}")

    # Show UCC data
    ucc_filings = enriched.get('ucc_filings', {})
    print(f"\nUCC Filings:")
    for borrower, filings in ucc_filings.items():
        if filings:
            print(f"  {borrower}: {len(filings)} filing(s)")

    # Show NEW Sunbiz data
    sunbiz_data = enriched.get('sunbiz_data', {})
    print(f"\nSunbiz Data (NEW):")

    if sunbiz_data:
        for borrower, data in sunbiz_data.items():
            print(f"\n  Borrower: {borrower}")
            if data:
                print(f"    ✓ Entity Found!")
                print(f"    Corporate Name: {data['corporate_name']}")
                print(f"    Document Number: {data['document_number']}")
                print(f"    Status: {data['status']}")

                if data['principal_address']:
                    addr = data['principal_address']
                    print(f"    Principal Address:")
                    print(f"      Street: {addr['street']}")
                    if addr['suite']:
                        print(f"      Suite: {addr['suite']}")
                    print(f"      City/State/Zip: {addr['city_state_zip']}")
                    print(f"      Full: {addr['full_address']}")

                if data['authorized_persons']:
                    print(f"    Authorized Persons ({len(data['authorized_persons'])}):")
                    for person in data['authorized_persons']:
                        print(f"      - {person['name']} ({person['title']})")
            else:
                print(f"    ✗ No Sunbiz match found")
    else:
        print("  ✗ No Sunbiz data")

    # Show complete data structure
    print("\n" + "="*70)
    print("COMPLETE DATA STRUCTURE (JSON)")
    print("="*70)
    print(json.dumps(enriched, indent=2))

finally:
    sunbiz.cleanup()
    print("\n✓ Browser cleaned up")
