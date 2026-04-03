"""Test script for Sunbiz lookup module."""
import logging
import json
from enrichment.sunbiz_lookup import SunbizLookup

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Test cases with different address formats
test_records = [
    {
        'doc_number': 'TEST001',
        'borrowers': 'ONTO POMPANO LLC',
        'loan_amount': 2788000.0,
        'description': 'Normal 2-line address with multiple authorized persons'
    },
    {
        'doc_number': 'TEST002',
        'borrowers': 'LIMP LAR INC',
        'loan_amount': 1200000.0,
        'description': '3-line address with suite number'
    }
]

def main():
    print("="*70)
    print("SUNBIZ LOOKUP MODULE TEST")
    print("="*70)

    # Initialize module
    sunbiz = SunbizLookup(config={
        'headless': False  # Set to False to watch the browser
    })

    try:
        for i, record in enumerate(test_records, 1):
            print(f"\n{'='*70}")
            print(f"TEST {i}: {record['description']}")
            print(f"{'='*70}")
            print(f"Borrower: {record['borrowers']}")

            # Process record
            enriched = sunbiz.process(record)

            # Display results
            sunbiz_data = enriched.get('sunbiz_data', {})

            if sunbiz_data:
                for borrower, data in sunbiz_data.items():
                    print(f"\n✓ Sunbiz data for: {borrower}")

                    if data:
                        print(f"\nEntity Information:")
                        print(f"  Corporate Name: {data['corporate_name']}")
                        print(f"  Document Number: {data['document_number']}")
                        print(f"  Status: {data['status']}")

                        if data['principal_address']:
                            addr = data['principal_address']
                            print(f"\nPrincipal Address:")
                            print(f"  Street: {addr['street']}")
                            if addr['suite']:
                                print(f"  Suite: {addr['suite']}")
                            print(f"  City/State/Zip: {addr['city_state_zip']}")
                            print(f"  Full Address: {addr['full_address']}")

                        if data['authorized_persons']:
                            print(f"\nAuthorized Persons ({len(data['authorized_persons'])}):")
                            for person in data['authorized_persons']:
                                print(f"  - {person['name']}")
                                print(f"    {person['title']}")
                    else:
                        print(f"  ✗ No exact match found")
            else:
                print(f"\n✗ No Sunbiz data retrieved")

            print()

        print("="*70)
        print("ALL TESTS COMPLETE")
        print("="*70)

    finally:
        # Cleanup
        sunbiz.cleanup()
        print("\n✓ Browser resources cleaned up")


if __name__ == "__main__":
    main()
