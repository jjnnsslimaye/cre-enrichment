"""Test script for Sunbiz name normalization and matching."""
import logging
import json
from enrichment.sunbiz_lookup import SunbizLookup, normalize_business_name

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def test_normalization():
    """Test the normalization function with various edge cases."""
    print("="*70)
    print("NORMALIZATION FUNCTION TEST")
    print("="*70)

    test_cases = [
        ("HB 1000-18 LLC", "HB 1000-18 L.L.C", True),
        ("LIM & COMPANY", "LIM AND COMPANY", True),
        ("ONTO POMPANO LLC", "ONTO POMPANO L.L.C", True),
        ("TEST, INC", "TEST INC", True),
        ("COMPANY A", "COMPANY B", False),
        ("123-456 LLC", "123-456 L.L.C.", True),
    ]

    for name1, name2, should_match in test_cases:
        norm1 = normalize_business_name(name1)
        norm2 = normalize_business_name(name2)
        matches = norm1 == norm2

        status = "✓" if matches == should_match else "✗"
        print(f"\n{status} Test:")
        print(f"  '{name1}' → '{norm1}'")
        print(f"  '{name2}' → '{norm2}'")
        print(f"  Match: {matches} (expected: {should_match})")

    print("\n" + "="*70)


def test_real_lookups():
    """Test with real Sunbiz lookups using edge case names."""
    print("\n" + "="*70)
    print("REAL SUNBIZ LOOKUP TEST WITH NORMALIZATION")
    print("="*70)

    # Test records with punctuation variations
    test_records = [
        {
            'doc_number': 'TEST001',
            'borrowers': 'ONTO POMPANO LLC',
            'description': 'Standard LLC format'
        },
        {
            'doc_number': 'TEST002',
            'borrowers': 'HB 1000-18 LLC',
            'description': 'Hyphenated number (should match HB 1000-18 L.L.C in database)'
        }
    ]

    sunbiz = SunbizLookup(config={'headless': False})

    try:
        for i, record in enumerate(test_records, 1):
            print(f"\n{'='*70}")
            print(f"TEST {i}: {record['description']}")
            print(f"{'='*70}")
            print(f"Borrower: {record['borrowers']}")
            print(f"Normalized: {normalize_business_name(record['borrowers'])}")

            # Process record
            enriched = sunbiz.process(record)

            # Display results
            sunbiz_data = enriched.get('sunbiz_data', {})

            if sunbiz_data:
                for borrower, data in sunbiz_data.items():
                    if data:
                        print(f"\n✓ Match found!")
                        print(f"  Corporate Name (from Sunbiz): {data['corporate_name']}")
                        print(f"  Document Number: {data['document_number']}")
                        print(f"  Status: {data['status']}")

                        if data['principal_address']:
                            print(f"  Address: {data['principal_address']['full_address']}")
                    else:
                        print(f"\n✗ No match found")
            else:
                print(f"\n✗ No Sunbiz data retrieved")

        print("\n" + "="*70)
        print("ALL TESTS COMPLETE")
        print("="*70)

    finally:
        sunbiz.cleanup()
        print("\n✓ Browser resources cleaned up")


if __name__ == "__main__":
    # First test normalization logic
    test_normalization()

    # Then test with real lookups
    test_real_lookups()
