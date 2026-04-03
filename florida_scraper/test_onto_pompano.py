"""Test UCC search for ONTO POMPANO LLC with updated Standard search logic."""
import json
import logging
from enrichment.ucc_xref import UCCCrossReference

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    logger.info("="*70)
    logger.info("TESTING UCC SEARCH FOR ONTO POMPANO LLC")
    logger.info("="*70)

    # Load the test loan
    with open('test_loan_with_ucc.json') as f:
        loan = json.load(f)

    logger.info("\nTest loan:")
    logger.info(json.dumps(loan, indent=2))

    # Create UCC module
    ucc_module = UCCCrossReference(config={
        'max_records_per_borrower': None,  # Get ALL records
        'enable_ocr': True,
        'headless': False,
    })

    try:
        # Process the loan
        logger.info("\n" + "="*70)
        logger.info("STARTING UCC ENRICHMENT")
        logger.info("="*70)

        enriched_loan = ucc_module.process(loan)

        # Show results
        logger.info("\n" + "="*70)
        logger.info("ENRICHED LOAN RESULT")
        logger.info("="*70)

        if enriched_loan.get('ucc_filings'):
            logger.info("\n✓ UCC filings found!")
            for borrower, filings in enriched_loan['ucc_filings'].items():
                logger.info(f"\n{borrower}: {len(filings)} filing(s)")
                for i, filing in enumerate(filings, 1):
                    logger.info(f"\n  Filing {i}:")
                    logger.info(f"    Status: {filing.get('Status')}")
                    logger.info(f"    Date Filed: {filing.get('Date Filed')}")
                    logger.info(f"    Document #: {filing.get('document_number')}")
                    if filing.get('collateral'):
                        logger.info(f"    Collateral: {filing['collateral'][:100]}...")
        else:
            logger.info("\n✗ No UCC filings found")

        # Save enriched result
        output_file = 'onto_pompano_enriched.json'
        with open(output_file, 'w') as f:
            json.dump(enriched_loan, f, indent=2)

        logger.info(f"\n✓ Enriched result saved to: {output_file}")

        # Show stats
        logger.info("\n" + "="*70)
        logger.info("STATISTICS")
        logger.info("="*70)
        stats = ucc_module.get_stats()
        for key, value in stats.items():
            logger.info(f"{key}: {value}")

    finally:
        # Cleanup
        ucc_module.cleanup()

    logger.info("\n✓ Test complete!")


if __name__ == "__main__":
    main()
