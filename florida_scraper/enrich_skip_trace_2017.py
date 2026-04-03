"""
Enrich 2017 Sunbiz data with skip trace contact information.

This script takes the 2017 Sunbiz-enriched loans and adds property owner contact
information via BatchData Skip Trace API.

Input: enriched_loans_sunbiz_2017_20260319_015205.json (532 loans with Sunbiz data)
Output: enriched_loans_skip_trace_2017_[timestamp].json
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any
import traceback

from enrichment.pipeline import EnrichmentPipeline
from enrichment.skip_trace import SkipTrace

# Configure logging
log_filename = f'enrichment_skip_trace_2017_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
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
INPUT_FILE = 'enriched_loans_sunbiz_2017_20260319_015205.json'
CHECKPOINT_INTERVAL = 10  # Save checkpoint every N records


def load_checkpoint() -> Dict[str, Any]:
    """Load checkpoint file if it exists.

    Returns:
        Dict with checkpoint data or empty dict if no checkpoint exists
    """
    checkpoint_file = 'checkpoint_skip_trace_2017.json'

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
    checkpoint_file = 'checkpoint_skip_trace_2017.json'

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
    output_file = f'enriched_loans_skip_trace_2017_{timestamp}.json'
    output_data = {
        'metadata': {
            'year': '2017',
            'processed_at': datetime.now().isoformat(),
            'total_records': len(enriched_loans),
        },
        'loans': enriched_loans
    }

    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)

    logger.info(f"✓ Saved {len(enriched_loans):,} enriched loans to: {output_file}")

    # Save detailed processing log
    log_file = f'processing_log_skip_trace_2017_{timestamp}.json'
    with open(log_file, 'w') as f:
        json.dump(processing_log, f, indent=2)

    logger.info(f"✓ Saved processing log to: {log_file}")

    # Calculate statistics
    successful_records = [rec for rec in processing_log if rec['status'] == 'success']
    failed_records = [rec for rec in processing_log if rec['status'] == 'failed']
    skipped_records = [rec for rec in processing_log if rec['status'] == 'skipped']

    # Skip trace statistics
    total_cost = 0.0
    total_matches = 0
    total_no_matches = 0
    total_api_errors = 0

    for loan in enriched_loans:
        skip_trace = loan.get('skip_trace_data', {})
        if skip_trace and 'summary' in skip_trace:
            summary = skip_trace['summary']
            total_cost += summary.get('cost', 0.0)
            total_matches += summary.get('match_count', 0)
            total_no_matches += summary.get('no_match_count', 0)
        elif skip_trace and 'error' in skip_trace:
            total_api_errors += 1

    # Save summary with statistics
    summary_file = f'enriched_summary_skip_trace_2017_{timestamp}.json'

    summary = {
        'year': '2017',
        'processed_at': datetime.now().isoformat(),
        'processing_stats': {
            'total_input': len(processing_log),
            'successful': len(successful_records),
            'failed': len(failed_records),
            'skipped': len(skipped_records),
            'success_rate': f"{(len(successful_records) / len(processing_log) * 100):.2f}%" if processing_log else "0%",
        },
        'skip_trace_stats': {
            'total_matches': total_matches,
            'total_no_matches': total_no_matches,
            'total_api_errors': total_api_errors,
            'total_cost': total_cost,
            'avg_cost_per_loan': total_cost / len(enriched_loans) if enriched_loans else 0.0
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
    """Process 2017 Sunbiz data through skip trace enrichment."""

    start_time = datetime.now()

    logger.info("\n" + "="*70)
    logger.info("2017 SKIP TRACE ENRICHMENT")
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
    logger.info("INITIALIZING SKIP TRACE PIPELINE")
    logger.info("="*70)

    pipeline = EnrichmentPipeline(modules=[
        SkipTrace(config={
            # API token loaded from .env automatically
            'skip_no_sunbiz': True  # Only process records with Sunbiz data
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

                    skip_trace = enriched.get('skip_trace_data', {})

                    # Determine if it was processed or skipped
                    if skip_trace:
                        if 'summary' in skip_trace:
                            matches = skip_trace['summary'].get('match_count', 0)
                            cost = skip_trace['summary'].get('cost', 0.0)

                            processing_log.append({
                                'doc_number': doc_number,
                                'borrowers': borrowers,
                                'status': 'success',
                                'matches': matches,
                                'cost': cost,
                                'processed_at': datetime.now().isoformat()
                            })

                            if record_num % 10 == 0:
                                logger.info(f"  ✓ Skip traced: {matches} match(es), ${cost:.2f}")
                        elif 'error' in skip_trace:
                            processing_log.append({
                                'doc_number': doc_number,
                                'borrowers': borrowers,
                                'status': 'failed',
                                'error': skip_trace.get('error', 'Unknown error'),
                                'processed_at': datetime.now().isoformat()
                            })
                    else:
                        # No Sunbiz data, skipped
                        processing_log.append({
                            'doc_number': doc_number,
                            'borrowers': borrowers,
                            'status': 'skipped',
                            'reason': 'No Sunbiz data',
                            'processed_at': datetime.now().isoformat()
                        })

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
        skipped = sum(1 for log in processing_log if log['status'] == 'skipped')

        # Save results
        logger.info("\n" + "="*70)
        logger.info("PROCESSING COMPLETE")
        logger.info("="*70)
        logger.info(f"Processing time: {duration/60:.1f} minutes ({duration/3600:.2f} hours)")
        logger.info(f"\nProcessing Summary:")
        logger.info(f"  Total input: {len(loans):,}")
        logger.info(f"  Successful: {successful:,}")
        logger.info(f"  Failed: {failed:,}")
        logger.info(f"  Skipped: {skipped:,}")
        logger.info(f"  Success rate: {(successful/len(loans)*100):.2f}%")

        # Skip trace statistics
        stats = pipeline.modules[0].get_stats()
        logger.info(f"\nSkip Trace Statistics:")
        logger.info(f"  API calls: {stats.get('api_calls', 0)}")
        logger.info(f"  Total matches: {stats.get('total_matches', 0)}")
        logger.info(f"  Total no matches: {stats.get('total_no_matches', 0)}")
        logger.info(f"  API errors: {stats.get('api_errors', 0)}")
        logger.info(f"  Total cost: ${stats.get('total_cost', 0.0):.2f}")

        # Save enriched results
        save_enriched_results(enriched_loans, processing_log)

        # Clean up checkpoint file after successful completion
        checkpoint_file = 'checkpoint_skip_trace_2017.json'
        if Path(checkpoint_file).exists():
            Path(checkpoint_file).unlink()
            logger.info(f"✓ Checkpoint file removed (processing complete)")

    finally:
        # Cleanup
        logger.info("\nCleaning up resources...")
        pipeline.cleanup()

    # Final summary
    logger.info("\n" + "="*70)
    logger.info("2017 SKIP TRACE ENRICHMENT COMPLETE")
    logger.info("="*70)
    logger.info(f"End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Total duration: {duration/60:.1f} minutes")
    logger.info("\n✓ Pipeline complete! Check output files for results.")


if __name__ == "__main__":
    main()
