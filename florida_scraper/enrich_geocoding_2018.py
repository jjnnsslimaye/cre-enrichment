"""
Enrich 2018 skip trace data with geocoding information.

This script takes the 2018 skip trace enriched loans and adds geographic coordinates
for both property addresses and Sunbiz principal addresses using the US Census Geocoding API.

Input: enriched_loans_skip_trace_2018_20260321_231140.json (661 loans with skip trace data)
Output: enriched_loans_geocoding_2018_[timestamp].json
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any
import traceback

from enrichment.pipeline import EnrichmentPipeline
from enrichment.geocoding import Geocoding

# Configure logging
log_filename = f'enrichment_geocoding_2018_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_filename),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Configuration
INPUT_FILE = 'enriched_loans_skip_trace_2018_20260321_231140.json'
CHECKPOINT_INTERVAL = 10  # Save checkpoint every N records


def load_checkpoint() -> Dict[str, Any]:
    """Load checkpoint file if it exists.

    Returns:
        Dict with checkpoint data or empty dict if no checkpoint exists
    """
    checkpoint_file = 'checkpoint_geocoding_2018.json'

    if Path(checkpoint_file).exists():
        logger.info(f"\n✓ Found checkpoint file: {checkpoint_file}")
        with open(checkpoint_file) as f:
            checkpoint = json.load(f)

        logger.info(f"  Last processed index: {checkpoint['last_processed_index']}")
        logger.info(f"  Records processed so far: {len(checkpoint['processing_log'])}")
        logger.info(f"  Enriched records so far: {len(checkpoint['enriched_loans'])}")

        return checkpoint
    else:
        logger.info(f"\nNo checkpoint file found, starting from beginning")
        return {
            'last_processed_index': -1,
            'enriched_loans': [],
            'processing_log': []
        }


def save_checkpoint(enriched_loans: List[Dict[str, Any]], processing_log: List[Dict[str, Any]],
                   last_index: int):
    """Save checkpoint to allow resuming.

    Args:
        enriched_loans: List of enriched loan records so far
        processing_log: List of per-record processing status so far
        last_index: Index of last processed record
    """
    checkpoint_file = 'checkpoint_geocoding_2018.json'

    checkpoint_data = {
        'last_processed_index': last_index,
        'enriched_loans': enriched_loans,
        'processing_log': processing_log,
        'saved_at': datetime.now().isoformat()
    }

    with open(checkpoint_file, 'w') as f:
        json.dump(checkpoint_data, f, indent=2)

    logger.info(f"  → Checkpoint saved: {last_index + 1} records processed")


def save_enriched_results(enriched_loans: List[Dict[str, Any]], processing_log: List[Dict[str, Any]]):
    """Save enriched results and processing log to JSON files.

    Args:
        enriched_loans: List of enriched loan records
        processing_log: List of per-record processing status
    """
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # Save full enriched data
    output_file = f'enriched_loans_geocoding_2018_{timestamp}.json'
    output_data = {
        'metadata': {
            'year': '2018',
            'processed_at': datetime.now().isoformat(),
            'total_records': len(enriched_loans),
        },
        'loans': enriched_loans
    }

    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)

    logger.info(f"✓ Saved {len(enriched_loans):,} enriched loans to: {output_file}")

    # Save detailed processing log
    log_file = f'processing_log_geocoding_2018_{timestamp}.json'
    with open(log_file, 'w') as f:
        json.dump(processing_log, f, indent=2)

    logger.info(f"✓ Saved processing log to: {log_file}")

    # Calculate statistics
    successful_records = [rec for rec in processing_log if rec['status'] == 'success']
    failed_records = [rec for rec in processing_log if rec['status'] == 'failed']

    # Geocoding statistics
    total_property_geocoded = 0
    total_property_matched = 0
    total_sunbiz_geocoded = 0
    total_sunbiz_matched = 0

    for loan in enriched_loans:
        geocoding = loan.get('geocoding_data', {})

        # Property address stats
        property_addr = geocoding.get('property_address')
        if property_addr:
            total_property_geocoded += 1
            if property_addr.get('matched'):
                total_property_matched += 1

        # Sunbiz addresses stats
        sunbiz_addrs = geocoding.get('sunbiz_addresses', {})
        for addr_data in sunbiz_addrs.values():
            if addr_data:
                total_sunbiz_geocoded += 1
                if addr_data.get('matched'):
                    total_sunbiz_matched += 1

    # Save summary with statistics
    summary_file = f'enriched_summary_geocoding_2018_{timestamp}.json'

    summary = {
        'year': '2018',
        'processed_at': datetime.now().isoformat(),
        'processing_stats': {
            'total_input': len(processing_log),
            'successful': len(successful_records),
            'failed': len(failed_records),
            'success_rate': f"{(len(successful_records) / len(processing_log) * 100):.2f}%" if processing_log else "0%",
        },
        'geocoding_stats': {
            'property_addresses_geocoded': total_property_geocoded,
            'property_addresses_matched': total_property_matched,
            'property_match_rate': f"{(total_property_matched / total_property_geocoded * 100):.1f}%" if total_property_geocoded > 0 else "0%",
            'sunbiz_addresses_geocoded': total_sunbiz_geocoded,
            'sunbiz_addresses_matched': total_sunbiz_matched,
            'sunbiz_match_rate': f"{(total_sunbiz_matched / total_sunbiz_geocoded * 100):.1f}%" if total_sunbiz_geocoded > 0 else "0%",
            'total_coordinates_found': total_property_matched + total_sunbiz_matched
        },
        'failed_records': [
            {
                'doc_number': rec['doc_number'],
                'borrowers': rec['borrowers'],
                'error': rec['error']
            } for rec in failed_records
        ]
    }

    with open(summary_file, 'w') as f:
        json.dump(summary, f, indent=2)

    logger.info(f"✓ Saved summary to: {summary_file}")


def main():
    """Process 2018 skip trace data through geocoding enrichment."""

    start_time = datetime.now()

    logger.info("\n" + "="*70)
    logger.info("2018 GEOCODING ENRICHMENT")
    logger.info("="*70)
    logger.info(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")

    # Load input data
    logger.info("\n" + "="*70)
    logger.info("LOADING INPUT DATA")
    logger.info("="*70)

    with open(INPUT_FILE, 'r') as f:
        data = json.load(f)

    loans = data.get('loans', [])
    logger.info(f"✓ Loaded {len(loans):,} loans from {INPUT_FILE}")

    # Create enrichment pipeline
    logger.info("\n" + "="*70)
    logger.info("INITIALIZING GEOCODING PIPELINE")
    logger.info("="*70)

    pipeline = EnrichmentPipeline(modules=[
        Geocoding(config={
            'geocode_property_address': True,
            'geocode_sunbiz_addresses': True,
            'request_delay': 0.5  # Be respectful to free Census API
        })
    ])

    try:
        # Load checkpoint if exists
        checkpoint = load_checkpoint()
        start_index = checkpoint['last_processed_index'] + 1
        enriched_loans = checkpoint['enriched_loans']
        processing_log = checkpoint['processing_log']

        if start_index > 0:
            logger.info(f"\n▶ Resuming from record {start_index + 1}/{len(loans)}")
        else:
            logger.info(f"\n▶ Starting from beginning")

        logger.info("\n" + "="*70)
        logger.info("PROCESSING LOANS")
        logger.info("="*70)

        # Process loans with detailed error handling
        for i, loan in enumerate(loans):
            # Skip already processed records
            if i < start_index:
                continue

            record_num = i + 1
            doc_number = loan.get('doc_number', 'UNKNOWN')
            borrowers = loan.get('borrowers', 'UNKNOWN')

            # Log progress every 10 records
            if record_num % 10 == 0 or record_num == 1:
                logger.info(f"\n[{record_num}/{len(loans)}] Processing doc_number: {doc_number}")
                records_processed = record_num - start_index
                elapsed = (datetime.now() - start_time).total_seconds()
                rate = records_processed / elapsed if elapsed > 0 else 0
                remaining_records = len(loans) - record_num
                remaining_time = remaining_records / rate if rate > 0 else 0
                logger.info(f"  Progress: {(record_num/len(loans)*100):.1f}% | Rate: {rate:.2f} loans/sec | ETA: {remaining_time/60:.1f} minutes")

            try:
                # Process through pipeline
                enriched = pipeline.process_record(loan)

                if enriched:
                    # Record successfully enriched
                    enriched_loans.append(enriched)

                    geocoding = enriched.get('geocoding_data', {})
                    property_match = geocoding.get('property_address', {}).get('matched', False) if geocoding.get('property_address') else False
                    sunbiz_matches = sum(1 for addr in geocoding.get('sunbiz_addresses', {}).values() if addr and addr.get('matched'))

                    processing_log.append({
                        'doc_number': doc_number,
                        'borrowers': borrowers,
                        'status': 'success',
                        'property_geocoded': property_match,
                        'sunbiz_geocoded_count': sunbiz_matches,
                        'processed_at': datetime.now().isoformat()
                    })

                    if record_num % 10 == 0:
                        logger.info(f"  ✓ Geocoded: Property={property_match}, Sunbiz={sunbiz_matches}")

            except Exception as e:
                # Record failed processing
                error_msg = str(e)
                error_trace = traceback.format_exc()

                logger.error(f"\n✗ ERROR processing doc_number {doc_number}:")
                logger.error(f"  Borrowers: {borrowers}")
                logger.error(f"  Error: {error_msg}")
                logger.error(f"  Full traceback:\n{error_trace}")

                processing_log.append({
                    'doc_number': doc_number,
                    'borrowers': borrowers,
                    'status': 'failed',
                    'error': error_msg,
                    'error_trace': error_trace,
                    'processed_at': datetime.now().isoformat()
                })

                # Continue processing next record despite error
                continue

            # Save checkpoint periodically
            if record_num % CHECKPOINT_INTERVAL == 0:
                save_checkpoint(enriched_loans, processing_log, i)

        # Save final checkpoint
        save_checkpoint(enriched_loans, processing_log, len(loans) - 1)

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        # Calculate statistics
        successful = sum(1 for log in processing_log if log['status'] == 'success')
        failed = sum(1 for log in processing_log if log['status'] == 'failed')

        # Save results
        logger.info("\n" + "="*70)
        logger.info("PROCESSING COMPLETE")
        logger.info("="*70)
        logger.info(f"Processing time: {duration/60:.1f} minutes ({duration/3600:.2f} hours)")
        logger.info(f"\nProcessing Summary:")
        logger.info(f"  Total input: {len(loans):,}")
        logger.info(f"  Successful: {successful:,}")
        logger.info(f"  Failed: {failed:,}")
        logger.info(f"  Success rate: {(successful/len(loans)*100):.2f}%")

        # Geocoding statistics
        stats = pipeline.modules[0].get_stats()
        logger.info(f"\nGeocoding Statistics:")
        logger.info(f"  Property addresses geocoded: {stats.get('property_addresses_geocoded', 0)}")
        logger.info(f"  Property addresses matched: {stats.get('property_addresses_matched', 0)}")
        logger.info(f"  Sunbiz addresses geocoded: {stats.get('sunbiz_addresses_geocoded', 0)}")
        logger.info(f"  Sunbiz addresses matched: {stats.get('sunbiz_addresses_matched', 0)}")
        logger.info(f"  API errors: {stats.get('api_errors', 0)}")

        # Save enriched results
        save_enriched_results(enriched_loans, processing_log)

        # Clean up checkpoint file after successful completion
        checkpoint_file = 'checkpoint_geocoding_2018.json'
        if Path(checkpoint_file).exists():
            Path(checkpoint_file).unlink()
            logger.info(f"✓ Checkpoint file removed (processing complete)")

    finally:
        # Cleanup
        logger.info("\nCleaning up resources...")
        pipeline.cleanup()

    # Final summary
    logger.info("\n" + "="*70)
    logger.info("2018 GEOCODING ENRICHMENT COMPLETE")
    logger.info("="*70)
    logger.info(f"End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Total duration: {duration/60:.1f} minutes")
    logger.info("\n✓ Pipeline complete! Check output files for results.")


if __name__ == "__main__":
    main()
