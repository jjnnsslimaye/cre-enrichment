"""Test script for Geocoding enrichment module.

This script tests the geocoding module on a small sample of enriched data.
"""

import json
import logging
from datetime import datetime
from typing import List, Dict, Any

from enrichment.pipeline import EnrichmentPipeline
from enrichment.geocoding import Geocoding

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def load_test_data(filename: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Load test data from skip trace enriched file.

    Args:
        filename: Path to enriched JSON file
        limit: Maximum number of records to load

    Returns:
        List of loan records
    """
    logger.info(f"Loading test data from {filename}...")

    with open(filename, 'r') as f:
        data = json.load(f)

    loans = data.get('loans', [])[:limit]

    logger.info(f"✓ Loaded {len(loans)} loans for testing")
    return loans


def print_geocoding_results(loan: Dict[str, Any]):
    """Pretty print geocoding results for a loan.

    Args:
        loan: Enriched loan record with geocoding_data
    """
    print("\n" + "="*70)
    print(f"LOAN: {loan.get('doc_number', 'UNKNOWN')}")
    print("="*70)
    print(f"Borrowers: {loan.get('borrowers', 'UNKNOWN')}")

    geocoding = loan.get('geocoding_data')

    if not geocoding:
        print("\n✗ No geocoding data")
        return

    # Property address geocoding
    property_geo = geocoding.get('property_address')
    print(f"\n{'='*70}")
    print("PROPERTY ADDRESS GEOCODING")
    print(f"{'='*70}")

    if property_geo:
        print(f"Input: {property_geo.get('input_address', 'N/A')}")
        print(f"Matched: {property_geo.get('matched', False)}")

        if property_geo.get('matched'):
            coords = property_geo.get('coordinates', {})
            print(f"Coordinates: ({coords.get('latitude')}, {coords.get('longitude')})")

            std_addr = property_geo.get('standardized_address', {})
            print(f"Standardized: {std_addr.get('full', 'N/A')}")
        else:
            print("No match found")
    else:
        print("No property address available to geocode")

    # Sunbiz addresses geocoding
    sunbiz_geo = geocoding.get('sunbiz_addresses', {})
    print(f"\n{'='*70}")
    print("SUNBIZ ADDRESSES GEOCODING")
    print(f"{'='*70}")

    if sunbiz_geo:
        for borrower_name, geo_result in sunbiz_geo.items():
            print(f"\n{'-'*70}")
            print(f"Borrower: {borrower_name}")
            print(f"{'-'*70}")

            if geo_result:
                print(f"Input: {geo_result.get('input_address', 'N/A')}")
                print(f"Matched: {geo_result.get('matched', False)}")

                if geo_result.get('matched'):
                    coords = geo_result.get('coordinates', {})
                    print(f"Coordinates: ({coords.get('latitude')}, {coords.get('longitude')})")

                    std_addr = geo_result.get('standardized_address', {})
                    print(f"Standardized: {std_addr.get('full', 'N/A')}")
                else:
                    print("No match found")
            else:
                print("Geocoding failed")
    else:
        print("No Sunbiz addresses to geocode")


def main():
    """Test geocoding module on sample data."""

    start_time = datetime.now()

    print("="*70)
    print("GEOCODING MODULE TEST")
    print("="*70)
    print(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}\n")

    # Load test data (5 loans from 2017 skip trace enriched data)
    test_loans = load_test_data('enriched_loans_skip_trace_2017_20260321_215755.json', limit=5)

    if not test_loans:
        print("✗ No test data available")
        return

    print(f"\nTesting with {len(test_loans)} loan(s)")

    # Create pipeline with geocoding module
    print("\n" + "="*70)
    print("INITIALIZING GEOCODING MODULE")
    print("="*70)

    pipeline = EnrichmentPipeline(modules=[
        Geocoding(config={
            'geocode_property_address': True,
            'geocode_sunbiz_addresses': True,
            'request_delay': 0.5  # Be nice to free API
        })
    ])

    # Process test loans
    print("\n" + "="*70)
    print("PROCESSING LOANS")
    print("="*70)

    enriched_loans = []

    try:
        for i, loan in enumerate(test_loans, 1):
            print(f"\n[{i}/{len(test_loans)}] Processing doc_number: {loan.get('doc_number', 'UNKNOWN')}")

            try:
                enriched = pipeline.process_record(loan)
                if enriched:
                    enriched_loans.append(enriched)

            except Exception as e:
                logger.error(f"  ✗ Error processing loan: {e}")
                continue

        # Print results
        print("\n" + "="*70)
        print("RESULTS")
        print("="*70)

        for loan in enriched_loans:
            print_geocoding_results(loan)

        # Summary
        print("\n" + "="*70)
        print("SUMMARY")
        print("="*70)
        print(f"Loans processed: {len(enriched_loans)}")

        # Module stats
        stats = pipeline.modules[0].get_stats()
        print(f"\nModule Statistics:")
        print(f"  Processed: {stats.get('processed', 0)}")
        print(f"  Property addresses geocoded: {stats.get('property_addresses_geocoded', 0)}")
        print(f"  Property addresses matched: {stats.get('property_addresses_matched', 0)}")
        print(f"  Sunbiz addresses geocoded: {stats.get('sunbiz_addresses_geocoded', 0)}")
        print(f"  Sunbiz addresses matched: {stats.get('sunbiz_addresses_matched', 0)}")
        print(f"  API errors: {stats.get('api_errors', 0)}")

        # Save results
        output_file = f'test_geocoding_results_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
        with open(output_file, 'w') as f:
            json.dump({
                'metadata': {
                    'processed_at': datetime.now().isoformat(),
                    'total_loans': len(enriched_loans)
                },
                'loans': enriched_loans
            }, f, indent=2)

        print(f"\n✓ Results saved to: {output_file}")

    finally:
        pipeline.cleanup()

    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()

    print("\n" + "="*70)
    print("TEST COMPLETE")
    print("="*70)
    print(f"Duration: {duration:.1f} seconds")
    print(f"End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")


if __name__ == "__main__":
    main()
