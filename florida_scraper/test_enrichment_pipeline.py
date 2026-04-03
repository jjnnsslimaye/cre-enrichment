"""Test the enrichment pipeline with sample loan data."""
import json
import logging
from datetime import datetime
from enrichment.pipeline import EnrichmentPipeline
from enrichment.filters import LoanAmountFilter
from enrichment.ucc_xref import UCCCrossReference

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('enrichment_test.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def main():
    """Test enrichment pipeline on sample loan data."""

    logger.info("="*70)
    logger.info("ENRICHMENT PIPELINE TEST")
    logger.info("="*70)

    # Load sample data from the file we already downloaded
    logger.info("\nLoading sample loan data...")
    with open('sample_yearly_data.json') as f:
        all_loans = json.load(f)

    # Take first 10 records for testing
    test_loans = all_loans[:10]
    logger.info(f"Testing with {len(test_loans)} loan records")

    # Create enrichment pipeline
    logger.info("\nBuilding enrichment pipeline...")

    pipeline = EnrichmentPipeline(modules=[
        # Module 1: Filter by loan amount
        LoanAmountFilter(min_amount=1000000.0),

        # Module 2: UCC cross-reference
        UCCCrossReference(config={
            'max_records_per_borrower': 3,  # Limit to 3 UCC records per borrower for testing
            'enable_ocr': True,
            'headless': False,
        })
    ])

    # Process the batch
    logger.info("\nStarting enrichment pipeline...")
    start_time = datetime.now()

    try:
        enriched_loans = pipeline.process_batch(test_loans)

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        # Print statistics
        logger.info("\n" + "="*70)
        logger.info("PIPELINE STATISTICS")
        logger.info("="*70)

        stats = pipeline.get_stats()
        logger.info(f"\nPipeline:")
        logger.info(f"  Total input: {stats['pipeline']['total_input']}")
        logger.info(f"  Total output: {stats['pipeline']['total_output']}")
        logger.info(f"  Total filtered: {stats['pipeline']['total_filtered']}")

        for module_stats in stats['modules']:
            logger.info(f"\n{module_stats['module']}:")
            for key, value in module_stats.items():
                if key != 'module':
                    logger.info(f"  {key}: {value}")

        logger.info(f"\nProcessing time: {duration:.1f} seconds")

        # Save enriched results
        output_file = f"enriched_loans_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(output_file, 'w') as f:
            json.dump(enriched_loans, f, indent=2)

        logger.info(f"\n✓ Enriched results saved to: {output_file}")

        # Show sample enriched record
        if enriched_loans:
            logger.info("\n" + "="*70)
            logger.info("SAMPLE ENRICHED RECORD")
            logger.info("="*70)
            logger.info(json.dumps(enriched_loans[0], indent=2)[:2000])

    finally:
        # Cleanup
        logger.info("\nCleaning up resources...")
        pipeline.cleanup()

    logger.info("\n✓ Test complete!")


if __name__ == "__main__":
    main()
