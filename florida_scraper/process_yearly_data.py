"""Process all yearly loan data (2017-2019) through the enrichment pipeline."""
import json
import logging
import boto3
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any
import traceback

from enrichment.pipeline import EnrichmentPipeline
from enrichment.filters import LoanAmountFilter
from enrichment.ucc_xref import UCCCrossReference

# Configure logging
log_filename = f'enrichment_yearly_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_filename),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# AWS Configuration (uses default AWS credential chain)
S3_BUCKET = 'cre-mortgages'

# Years to process (start with 2017 only)
YEARS = ['2019']

# Checkpoint configuration
CHECKPOINT_INTERVAL = 10  # Save checkpoint every N records


def load_yearly_loans(bucket: str, years: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """Load all loan data from yearly S3 partitions.

    Args:
        bucket: S3 bucket name
        years: List of years to load

    Returns:
        Dict mapping year -> list of loan records
    """
    logger.info("="*70)
    logger.info("LOADING YEARLY LOAN DATA FROM S3")
    logger.info("="*70)

    s3 = boto3.client(
        's3',
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY
    )

    yearly_data = {}
    total_loans = 0

    for year in years:
        s3_key = f'florida/broward/yearly/{year}/mortgages.json'
        logger.info(f"\nLoading {year} data from s3://{bucket}/{s3_key}")

        try:
            response = s3.get_object(Bucket=bucket, Key=s3_key)
            data = json.loads(response['Body'].read())

            if isinstance(data, list):
                yearly_data[year] = data
                total_loans += len(data)
                logger.info(f"  ✓ Loaded {len(data):,} loans from {year}")
            else:
                logger.error(f"  ✗ Unexpected data format for {year}")
                yearly_data[year] = []

        except Exception as e:
            logger.error(f"  ✗ Error loading {year}: {e}")
            yearly_data[year] = []

    logger.info(f"\n{'='*70}")
    logger.info(f"TOTAL LOANS LOADED: {total_loans:,}")
    logger.info(f"{'='*70}")

    return yearly_data


def load_checkpoint(year: str) -> Dict[str, Any]:
    """Load checkpoint file if it exists.

    Args:
        year: Year being processed

    Returns:
        Dict with checkpoint data or empty dict if no checkpoint exists
    """
    checkpoint_file = f'checkpoint_{year}.json'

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
                   last_index: int, year: str):
    """Save checkpoint to allow resuming.

    Args:
        enriched_loans: List of enriched loan records so far
        processing_log: List of per-record processing status so far
        last_index: Index of last processed record
        year: Year being processed
    """
    checkpoint_file = f'checkpoint_{year}.json'

    checkpoint_data = {
        'last_processed_index': last_index,
        'enriched_loans': enriched_loans,
        'processing_log': processing_log,
        'saved_at': datetime.now().isoformat()
    }

    with open(checkpoint_file, 'w') as f:
        json.dump(checkpoint_data, f, indent=2)

    logger.info(f"  → Checkpoint saved: {last_index + 1} records processed")


def save_enriched_results(enriched_loans: List[Dict[str, Any]], processing_log: List[Dict[str, Any]], year: str):
    """Save enriched results and processing log to JSON files.

    Args:
        enriched_loans: List of enriched loan records
        processing_log: List of per-record processing status
        year: Year being processed
    """
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # Save full enriched data
    output_file = f'enriched_loans_{year}_{timestamp}.json'
    output_data = {
        'metadata': {
            'year': year,
            'processed_at': datetime.now().isoformat(),
            'total_records': len(enriched_loans),
        },
        'loans': enriched_loans
    }

    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)

    logger.info(f"✓ Saved {len(enriched_loans):,} enriched loans to: {output_file}")

    # Save detailed processing log
    log_file = f'processing_log_{year}_{timestamp}.json'
    with open(log_file, 'w') as f:
        json.dump(processing_log, f, indent=2)

    logger.info(f"✓ Saved processing log to: {log_file}")

    # Save summary with statistics
    summary_file = f'enriched_summary_{year}_{timestamp}.json'

    successful_records = [rec for rec in processing_log if rec['status'] == 'success']
    failed_records = [rec for rec in processing_log if rec['status'] == 'failed']
    filtered_records = [rec for rec in processing_log if rec['status'] == 'filtered']

    summary = {
        'year': year,
        'processed_at': datetime.now().isoformat(),
        'processing_stats': {
            'total_input': len(processing_log),
            'successful': len(successful_records),
            'failed': len(failed_records),
            'filtered': len(filtered_records),
            'success_rate': f"{(len(successful_records) / len(processing_log) * 100):.2f}%" if processing_log else "0%",
        },
        'ucc_stats': {
            'loans_with_ucc': sum(1 for loan in enriched_loans if loan.get('ucc_filings')),
            'loans_without_ucc': sum(1 for loan in enriched_loans if not loan.get('ucc_filings')),
            'total_ucc_filings': sum(
                sum(len(filings) for filings in loan.get('ucc_filings', {}).values())
                for loan in enriched_loans
            ),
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
    """Process all yearly data through enrichment pipeline."""

    start_time = datetime.now()

    logger.info("\n" + "="*70)
    logger.info("FLORIDA LOAN ENRICHMENT PIPELINE - YEARLY DATA PROCESSING")
    logger.info("="*70)
    logger.info(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Years to process: {', '.join(YEARS)}")

    # Load all yearly data
    yearly_loans = load_yearly_loans(S3_BUCKET, YEARS)

    # Create enrichment pipeline
    logger.info("\n" + "="*70)
    logger.info("INITIALIZING ENRICHMENT PIPELINE")
    logger.info("="*70)

    pipeline = EnrichmentPipeline(modules=[
        # Module 1: Filter by loan amount >= $1M
        LoanAmountFilter(min_amount=1000000.0),

        # Module 2: UCC cross-reference
        UCCCrossReference(config={
            'max_records_per_borrower': None,  # Get ALL UCC records
            'enable_ocr': True,
            'headless': True,  # Run headless for batch processing
            'download_dir': '/tmp',
        })
    ])

    try:
        # Process each year
        for year in YEARS:
            loans = yearly_loans.get(year, [])

            if not loans:
                logger.warning(f"\nNo loans to process for {year}, skipping...")
                continue

            logger.info("\n" + "="*70)
            logger.info(f"PROCESSING {year} LOANS")
            logger.info("="*70)
            logger.info(f"Total loans: {len(loans):,}")

            year_start = datetime.now()

            # Load checkpoint if exists
            checkpoint = load_checkpoint(year)
            start_index = checkpoint['last_processed_index'] + 1
            enriched_loans = checkpoint['enriched_loans']
            processing_log = checkpoint['processing_log']

            if start_index > 0:
                logger.info(f"\n▶ Resuming from record {start_index + 1}/{len(loans)}")
            else:
                logger.info(f"\n▶ Starting from beginning")

            # Process loans with detailed error handling
            for i, loan in enumerate(loans):
                # Skip already processed records
                if i < start_index:
                    continue

                record_num = i + 1
                doc_number = loan.get('doc_number', 'UNKNOWN')
                borrowers = loan.get('borrowers', 'UNKNOWN')
                loan_amount = loan.get('loan_amount', 0)

                # Log progress every 10 records
                if record_num % 10 == 0 or record_num == 1:
                    logger.info(f"\n[{record_num}/{len(loans)}] Processing doc_number: {doc_number}")
                    records_processed = record_num - start_index
                    elapsed = (datetime.now() - year_start).total_seconds()
                    rate = records_processed / elapsed if elapsed > 0 else 0
                    remaining_records = len(loans) - record_num
                    remaining_time = remaining_records / rate if rate > 0 else 0
                    logger.info(f"  Progress: {(record_num/len(loans)*100):.1f}% | Rate: {rate:.2f} loans/sec | ETA: {remaining_time/3600:.1f} hours")

                try:
                    # Process through pipeline
                    enriched = pipeline.process_record(loan)

                    if enriched is None:
                        # Record was filtered out
                        processing_log.append({
                            'doc_number': doc_number,
                            'borrowers': borrowers,
                            'loan_amount': loan_amount,
                            'status': 'filtered',
                            'reason': 'Did not pass filters (loan_amount < $1M)',
                            'processed_at': datetime.now().isoformat()
                        })
                    else:
                        # Record successfully enriched
                        enriched_loans.append(enriched)

                        ucc_filings = enriched.get('ucc_filings')
                        ucc_count = sum(len(v) for v in ucc_filings.values()) if ucc_filings else 0

                        processing_log.append({
                            'doc_number': doc_number,
                            'borrowers': borrowers,
                            'loan_amount': loan_amount,
                            'status': 'success',
                            'ucc_filings_found': ucc_count,
                            'processed_at': datetime.now().isoformat()
                        })

                        if record_num % 10 == 0:
                            logger.info(f"  ✓ Enriched: {ucc_count} UCC filing(s) found")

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
                        'loan_amount': loan_amount,
                        'status': 'failed',
                        'error': error_msg,
                        'error_trace': error_trace,
                        'processed_at': datetime.now().isoformat()
                    })

                    # Continue processing next record despite error
                    continue

                # Save checkpoint periodically
                if record_num % CHECKPOINT_INTERVAL == 0:
                    save_checkpoint(enriched_loans, processing_log, i, year)

            # Save final checkpoint
            save_checkpoint(enriched_loans, processing_log, len(loans) - 1, year)

            year_end = datetime.now()
            year_duration = (year_end - year_start).total_seconds()

            # Calculate statistics
            successful = sum(1 for log in processing_log if log['status'] == 'success')
            failed = sum(1 for log in processing_log if log['status'] == 'failed')
            filtered = sum(1 for log in processing_log if log['status'] == 'filtered')

            # Save results
            logger.info("\n" + "="*70)
            logger.info(f"{year} PROCESSING COMPLETE")
            logger.info("="*70)
            logger.info(f"Processing time: {year_duration/60:.1f} minutes ({year_duration/3600:.2f} hours)")
            logger.info(f"\nProcessing Summary:")
            logger.info(f"  Total input: {len(loans):,}")
            logger.info(f"  Successful: {successful:,}")
            logger.info(f"  Failed: {failed:,}")
            logger.info(f"  Filtered: {filtered:,}")
            logger.info(f"  Success rate: {(successful/len(loans)*100):.2f}%")

            # UCC statistics
            loans_with_ucc = sum(1 for loan in enriched_loans if loan.get('ucc_filings'))
            total_ucc_filings = sum(
                sum(len(filings) for filings in loan.get('ucc_filings', {}).values())
                for loan in enriched_loans
            )

            logger.info(f"\nUCC Statistics:")
            logger.info(f"  Loans with UCC filings: {loans_with_ucc:,}")
            logger.info(f"  Total UCC filings found: {total_ucc_filings:,}")

            # Save enriched results for this year
            save_enriched_results(enriched_loans, processing_log, year)

            # Clean up checkpoint file after successful completion
            checkpoint_file = f'checkpoint_{year}.json'
            if Path(checkpoint_file).exists():
                Path(checkpoint_file).unlink()
                logger.info(f"✓ Checkpoint file removed (processing complete)")

            logger.info(f"\n✓ {year} complete!\n")

    finally:
        # Cleanup
        logger.info("\nCleaning up resources...")
        pipeline.cleanup()

    # Final summary
    end_time = datetime.now()
    total_duration = (end_time - start_time).total_seconds()

    logger.info("\n" + "="*70)
    logger.info("ALL YEARLY DATA PROCESSING COMPLETE")
    logger.info("="*70)
    logger.info(f"End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Total duration: {total_duration/3600:.2f} hours")
    logger.info("\n✓ Pipeline complete! Check output files for results.")


if __name__ == "__main__":
    main()
