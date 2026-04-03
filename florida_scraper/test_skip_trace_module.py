"""Test script for SkipTrace enrichment module.

This script tests the skip trace module on a small sample of Sunbiz-enriched data.
"""

import json
import logging
from datetime import datetime
from typing import List, Dict, Any

from enrichment.pipeline import EnrichmentPipeline
from enrichment.skip_trace import SkipTrace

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
    """Load test data from Sunbiz-enriched file.

    Args:
        filename: Path to enriched JSON file
        limit: Maximum number of records to load

    Returns:
        List of loan records
    """
    logger.info(f"Loading test data from {filename}...")

    with open(filename, 'r') as f:
        data = json.load(f)

    loans = data.get('loans', [])

    # Filter for loans with Sunbiz data and addresses
    loans_with_addresses = []
    for loan in loans:
        sunbiz_data = loan.get('sunbiz_data')
        if not sunbiz_data:
            continue

        # Check if at least one borrower has a principal address
        has_address = False
        for entity_data in sunbiz_data.values():
            if entity_data and entity_data.get('principal_address'):
                has_address = True
                break

        if has_address:
            loans_with_addresses.append(loan)

        if len(loans_with_addresses) >= limit:
            break

    logger.info(f"✓ Loaded {len(loans_with_addresses)} loans with Sunbiz addresses")
    return loans_with_addresses


def print_skip_trace_results(loan: Dict[str, Any]):
    """Pretty print skip trace results for a loan.

    Args:
        loan: Enriched loan record with skip_trace_data
    """
    print("\n" + "="*70)
    print(f"LOAN: {loan.get('doc_number', 'UNKNOWN')}")
    print("="*70)
    print(f"Borrowers: {loan.get('borrowers', 'UNKNOWN')}")
    print(f"Loan Amount: ${loan.get('loan_amount', 0):,.2f}")

    skip_trace = loan.get('skip_trace_data')

    if not skip_trace:
        print("\n✗ No skip trace data")
        return

    if 'error' in skip_trace:
        print(f"\n✗ Error: {skip_trace['error']}")
        return

    # Summary
    summary = skip_trace.get('summary', {})
    print(f"\nSummary:")
    print(f"  Matches: {summary.get('match_count', 0)}")
    print(f"  No Matches: {summary.get('no_match_count', 0)}")
    print(f"  Errors: {summary.get('error_count', 0)}")
    print(f"  Cost: ${summary.get('cost', 0.0):.2f}")

    # Person details
    persons = skip_trace.get('persons', [])

    for i, person in enumerate(persons, 1):
        print(f"\n{'-'*70}")
        print(f"BORROWER {i}: {person.get('borrower_name', 'UNKNOWN')}")
        print(f"{'-'*70}")
        print(f"Corporate Name: {person.get('corporate_name', 'UNKNOWN')}")
        print(f"Input Address: {person.get('input_address', 'UNKNOWN')}")
        print(f"Matched: {person.get('matched', False)}")

        if person.get('matched'):
            # Owner name
            owner = person.get('owner_name', {})
            owner_full = f"{owner.get('first', '')} {owner.get('last', '')}".strip()
            print(f"\nOwner: {owner_full}")

            # Standardized address
            std_addr = person.get('standardized_address', {})
            print(f"Standardized Address: {std_addr.get('formatted', 'N/A')}")

            # Emails
            emails = person.get('emails', [])
            if emails:
                print(f"\nEmails ({len(emails)}):")
                for email in emails:
                    print(f"  - {email}")
            else:
                print("\nEmails: None")

            # Phone numbers
            phones = person.get('phone_numbers', [])
            if phones:
                print(f"\nPhone Numbers ({len(phones)}):")
                for phone in phones:
                    reachable = '✓' if phone.get('reachable') else '✗'
                    tcpa = ' [TCPA]' if phone.get('tcpa') else ''
                    print(f"  - {phone.get('number', 'N/A')} ({phone.get('type', 'Unknown')})")
                    print(f"    Score: {phone.get('score', 'N/A')}, Reachable: {reachable}{tcpa}")
                    print(f"    Carrier: {phone.get('carrier', 'Unknown')}")
            else:
                print("\nPhone Numbers: None")

            # Flags
            flags = []
            if person.get('litigator'):
                flags.append('LITIGATOR')
            if person.get('bankruptcy'):
                flags.append('BANKRUPTCY')
            if person.get('dnc'):
                flags.append('DNC')
            if person.get('involuntary_lien'):
                flags.append('LIEN')

            if flags:
                print(f"\nFlags: {', '.join(flags)}")


def main():
    """Test skip trace module on sample data."""

    start_time = datetime.now()

    print("="*70)
    print("SKIP TRACE MODULE TEST")
    print("="*70)
    print(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}\n")

    # Load test data (5 loans from 2017 Sunbiz-enriched data)
    test_loans = load_test_data('enriched_loans_sunbiz_2017_20260319_015205.json', limit=5)

    if not test_loans:
        print("✗ No test data available")
        return

    print(f"\nTesting with {len(test_loans)} loan(s)")

    # Create pipeline with skip trace module
    print("\n" + "="*70)
    print("INITIALIZING SKIP TRACE MODULE")
    print("="*70)

    pipeline = EnrichmentPipeline(modules=[
        SkipTrace(config={
            # API token loaded from .env automatically
            'skip_no_sunbiz': True  # Only process records with Sunbiz data
        })
    ])

    # Process test loans
    print("\n" + "="*70)
    print("PROCESSING LOANS")
    print("="*70)

    enriched_loans = []
    total_cost = 0.0

    try:
        for i, loan in enumerate(test_loans, 1):
            print(f"\n[{i}/{len(test_loans)}] Processing doc_number: {loan.get('doc_number', 'UNKNOWN')}")

            try:
                enriched = pipeline.process_record(loan)
                if enriched:
                    enriched_loans.append(enriched)

                    # Track cost
                    skip_trace = enriched.get('skip_trace_data', {})
                    if skip_trace and 'summary' in skip_trace:
                        cost = skip_trace['summary'].get('cost', 0.0)
                        total_cost += cost
                        print(f"  ✓ Cost: ${cost:.2f}")

            except Exception as e:
                logger.error(f"  ✗ Error processing loan: {e}")
                continue

        # Print results
        print("\n" + "="*70)
        print("RESULTS")
        print("="*70)

        for loan in enriched_loans:
            print_skip_trace_results(loan)

        # Summary
        print("\n" + "="*70)
        print("SUMMARY")
        print("="*70)
        print(f"Loans processed: {len(enriched_loans)}")
        print(f"Total cost: ${total_cost:.2f}")

        # Module stats
        stats = pipeline.modules[0].get_stats()
        print(f"\nModule Statistics:")
        print(f"  Processed: {stats.get('processed', 0)}")
        print(f"  API calls: {stats.get('api_calls', 0)}")
        print(f"  Total matches: {stats.get('total_matches', 0)}")
        print(f"  Total no matches: {stats.get('total_no_matches', 0)}")
        print(f"  API errors: {stats.get('api_errors', 0)}")
        print(f"  Total cost: ${stats.get('total_cost', 0.0):.2f}")

        # Save results
        output_file = f'test_skip_trace_results_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
        with open(output_file, 'w') as f:
            json.dump({
                'metadata': {
                    'processed_at': datetime.now().isoformat(),
                    'total_loans': len(enriched_loans),
                    'total_cost': total_cost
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
