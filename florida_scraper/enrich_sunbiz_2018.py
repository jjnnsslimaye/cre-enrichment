"""Enrich 2018 loan data with Sunbiz corporate information.

This script takes the already-enriched 2018 data (which has UCC filings) and adds
Sunbiz corporate lookup data for loans that have UCC hits.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any
import traceback

from enrichment.filters import HasUCCFilter
from enrichment.sunbiz_lookup import SunbizLookup

# Configure logging
log_filename = f'enrichment_sunbiz_2018_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_filename),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Input file (already has UCC data)
INPUT_FILE = 'enriched_loans_2018_20260321_065935.json'

# Checkpoint configuration
CHECKPOINT_INTERVAL = 10  # Save checkpoint every N records


def load_enriched_data(filename: str) -> List[Dict[str, Any]]:
    """Load already-enriched loan data from JSON file.

    Args:
        filename: Path to enriched loans JSON file

    Returns:
        List of loan records
    """
    logger.info("="*70)
    logger.info("LOADING ENRICHED LOAN DATA")
    logger.info("="*70)
    logger.info(f"Input file: {filename}")

    with open(filename, 'r') as f:
        data = json.load(f)

    loans = data.get('loans', [])
    metadata = data.get('metadata', {})

    logger.info(f"Loaded {len(loans):,} loans from {metadata.get('year', 'UNKNOWN')}")
    logger.info("="*70)

    return loans


def load_checkpoint() -> Dict[str, Any]:
    """Load checkpoint file if it exists.

    Returns:
        Dict with checkpoint data or empty dict if no checkpoint exists
    """
    checkpoint_file = 'checkpoint_sunbiz_2018.json'

    if Path(checkpoint_file).exists():
        logger.info(f"\n✓ Found checkpoint file: {checkpoint_file}")
        with open(checkpoint_file) as f:
            checkpoint = json.load(f)

        logger.info(f"  Last processed index: {checkpoint['last_processed_index']}")
        logger.info(f"  Records enriched so far: {len(checkpoint['enriched_loans'])}")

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
    checkpoint_file = 'checkpoint_sunbiz_2018.json'

    checkpoint_data = {
        'last_processed_index': last_index,
        'enriched_loans': enriched_loans,
        'processing_log': processing_log,
        'saved_at': datetime.now().isoformat()
    }

    with open(checkpoint_file, 'w') as f:
        json.dump(checkpoint_data, f, indent=2)

    logger.info(f"  → Checkpoint saved: {last_index + 1} records processed")


def save_final_results(enriched_loans: List[Dict[str, Any]], processing_log: List[Dict[str, Any]]):
    """Save final enriched results to JSON files.

    Args:
        enriched_loans: List of enriched loan records
        processing_log: List of per-record processing status
    """
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # Save full enriched data
    output_file = f'enriched_loans_sunbiz_2018_{timestamp}.json'
    output_data = {
        'metadata': {
            'year': '2018',
            'processed_at': datetime.now().isoformat(),
            'total_records': len(enriched_loans),
            'enrichment_steps': ['loan_amount_filter', 'ucc_xref', 'has_ucc_filter', 'sunbiz_lookup']
        },
        'loans': enriched_loans
    }

    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)

    logger.info(f"✓ Saved {len(enriched_loans):,} enriched loans to: {output_file}")

    # Save processing log
    log_file = f'processing_log_sunbiz_2018_{timestamp}.json'
    with open(log_file, 'w') as f:
        json.dump(processing_log, f, indent=2)

    logger.info(f"✓ Saved processing log to: {log_file}")

    # Save summary
    summary_file = f'enriched_summary_sunbiz_2018_{timestamp}.json'

    successful_records = [rec for rec in processing_log if rec['status'] == 'success']
    failed_records = [rec for rec in processing_log if rec['status'] == 'failed']
    filtered_records = [rec for rec in processing_log if rec['status'] == 'filtered']

    # Count Sunbiz hits
    loans_with_sunbiz = 0
    total_sunbiz_entities = 0
    for loan in enriched_loans:
        sunbiz_data = loan.get('sunbiz_data', {})
        if sunbiz_data:
            for borrower, data in sunbiz_data.items():
                if data:
                    loans_with_sunbiz += 1
                    total_sunbiz_entities += 1
                    break  # Count loan only once

    summary = {
        'year': '2018',
        'processed_at': datetime.now().isoformat(),
        'processing_stats': {
            'total_input': len(processing_log),
            'successful': len(successful_records),
            'failed': len(failed_records),
            'filtered': len(filtered_records),
            'success_rate': f"{(len(successful_records) / len(processing_log) * 100):.2f}%" if processing_log else "0%",
        },
        'sunbiz_stats': {
            'loans_with_sunbiz_data': loans_with_sunbiz,
            'total_entities_found': total_sunbiz_entities,
            'sunbiz_hit_rate': f"{(loans_with_sunbiz / len(enriched_loans) * 100):.1f}%" if enriched_loans else "0%"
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
    """Enrich 2018 loan data with Sunbiz information."""

    start_time = datetime.now()

    logger.info("\n" + "="*70)
    logger.info("FLORIDA LOAN ENRICHMENT - SUNBIZ LOOKUP (2018)")
    logger.info("="*70)
    logger.info(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")

    # Load enriched data
    loans = load_enriched_data(INPUT_FILE)

    # Initialize filter and enrichment modules
    logger.info("\n" + "="*70)
    logger.info("INITIALIZING MODULES")
    logger.info("="*70)

    ucc_filter = HasUCCFilter()
    sunbiz_lookup = SunbizLookup(config={
        'headless': True  # Run headless for batch processing
    })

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
    logger.info(f"Total loans: {len(loans):,}")

    process_start = datetime.now()

    try:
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
                elapsed = (datetime.now() - process_start).total_seconds()
                rate = records_processed / elapsed if elapsed > 0 else 0
                remaining_records = len(loans) - record_num
                remaining_time = remaining_records / rate if rate > 0 else 0
                logger.info(f"  Progress: {(record_num/len(loans)*100):.1f}% | Rate: {rate:.2f} loans/sec | ETA: {remaining_time/3600:.1f} hours")

            try:
                # Apply UCC filter
                filtered = ucc_filter.process(loan)

                if filtered is None:
                    # Filtered out (no UCC hits)
                    processing_log.append({
                        'doc_number': doc_number,
                        'borrowers': borrowers,
                        'status': 'filtered',
                        'reason': 'No UCC filings found',
                        'processed_at': datetime.now().isoformat()
                    })
                    continue

                # Apply Sunbiz enrichment
                enriched = sunbiz_lookup.process(filtered)

                # Record successfully enriched
                enriched_loans.append(enriched)

                sunbiz_data = enriched.get('sunbiz_data', {})
                entities_found = sum(1 for data in sunbiz_data.values() if data is not None) if sunbiz_data else 0

                processing_log.append({
                    'doc_number': doc_number,
                    'borrowers': borrowers,
                    'status': 'success',
                    'sunbiz_entities_found': entities_found,
                    'processed_at': datetime.now().isoformat()
                })

                if record_num % 10 == 0:
                    logger.info(f"  ✓ Enriched: {entities_found} Sunbiz entity(ies) found")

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

        # Calculate statistics
        successful = sum(1 for log in processing_log if log['status'] == 'success')
        failed = sum(1 for log in processing_log if log['status'] == 'failed')
        filtered = sum(1 for log in processing_log if log['status'] == 'filtered')

        # Save results
        logger.info("\n" + "="*70)
        logger.info("PROCESSING COMPLETE")
        logger.info("="*70)

        end_time = datetime.now()
        duration = (end_time - process_start).total_seconds()

        logger.info(f"Processing time: {duration/60:.1f} minutes ({duration/3600:.2f} hours)")
        logger.info(f"\nProcessing Summary:")
        logger.info(f"  Total input: {len(loans):,}")
        logger.info(f"  Successful: {successful:,}")
        logger.info(f"  Failed: {failed:,}")
        logger.info(f"  Filtered (no UCC): {filtered:,}")
        logger.info(f"  Success rate: {(successful/len(loans)*100):.2f}%")

        # Save final results
        save_final_results(enriched_loans, processing_log)

        # Clean up checkpoint file
        checkpoint_file = 'checkpoint_sunbiz_2018.json'
        if Path(checkpoint_file).exists():
            Path(checkpoint_file).unlink()
            logger.info(f"✓ Checkpoint file removed (processing complete)")

    finally:
        # Cleanup
        logger.info("\nCleaning up resources...")
        sunbiz_lookup.cleanup()

    logger.info("\n" + "="*70)
    logger.info("SUNBIZ ENRICHMENT COMPLETE")
    logger.info("="*70)
    logger.info(f"End time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Total duration: {(datetime.now() - start_time).total_seconds()/3600:.2f} hours")
    logger.info("\n✓ Pipeline complete! Check output files for results.")


if __name__ == "__main__":
    main()
