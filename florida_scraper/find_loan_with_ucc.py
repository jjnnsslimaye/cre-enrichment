"""Search 2017 loans to find one with UCC filings."""
import json
import time
import logging
from playwright.sync_api import sync_playwright
from helpers import (
    accept_terms,
    fill_florida_search_form,
    wait_for_search_results,
)

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)


def has_ucc_results(page, borrower_name):
    """Check if a borrower has UCC results.

    Returns: True if results found, False otherwise
    """
    try:
        # Navigate and search
        page.goto('https://floridaucc.com/search', wait_until='domcontentloaded')
        time.sleep(3)

        if not accept_terms(page):
            return False

        if not fill_florida_search_form(page, borrower_name):
            return False

        if not wait_for_search_results(page):
            return False

        return True

    except Exception as e:
        logger.debug(f"Error checking {borrower_name}: {e}")
        return False


def main():
    logger.info("="*70)
    logger.info("SEARCHING FOR LOAN WITH UCC FILINGS")
    logger.info("="*70)

    # Load 2017 data
    logger.info("\nLoading 2017 loan data...")
    with open('sample_yearly_data.json') as f:
        loans = json.load(f)

    # Filter for large loans
    large_loans = [loan for loan in loans if loan.get('loan_amount') and loan['loan_amount'] >= 1000000]
    logger.info(f"Found {len(large_loans)} loans >= $1M")

    # Start browser
    logger.info("\nStarting browser...")
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=['--disable-blink-features=AutomationControlled']
        )
        context = browser.new_context(
            user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
            viewport={'width': 1920, 'height': 1080},
            locale='en-US',
            timezone_id='America/New_York',
        )
        page = context.new_page()
        page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
        """)

        logger.info("Searching for loan with UCC filings...\n")

        for i, loan in enumerate(large_loans, 1):
            borrowers = loan.get('borrowers', '')
            # Get first borrower name
            first_borrower = borrowers.split(', ')[0] if borrowers else ''

            if not first_borrower:
                continue

            logger.info(f"[{i}/{len(large_loans)}] Checking: {first_borrower} (loan_amount=${loan['loan_amount']:,.0f})")

            if has_ucc_results(page, first_borrower):
                logger.info(f"\n{'='*70}")
                logger.info("✓ FOUND LOAN WITH UCC FILINGS!")
                logger.info(f"{'='*70}")
                logger.info(f"\nLoan details:")
                logger.info(json.dumps(loan, indent=2))
                logger.info(f"\nBorrower with UCC: {first_borrower}")

                # Save this loan for testing
                with open('test_loan_with_ucc.json', 'w') as f:
                    json.dump(loan, f, indent=2)
                logger.info(f"\n✓ Saved to: test_loan_with_ucc.json")
                break

            time.sleep(2)  # Rate limiting

        browser.close()


if __name__ == "__main__":
    main()
