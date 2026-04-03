"""
Florida UCC Scraper - Standalone Production Version

Scrapes UCC filings from the Florida UCC website.

Input: Search terms from S3 loan data files
Output: JSON file with scraped results (can be loaded into database separately)

Features:
- S3-driven input
- Retry logic for transient errors
- TIFF download and OCR for collateral extraction
- Detail view pagination
- Production-grade error handling and logging
"""

import time
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional
from playwright.sync_api import sync_playwright
import boto3
from botocore.exceptions import ClientError

from helpers import (
    accept_terms,
    fill_florida_search_form,
    wait_for_search_results,
    click_first_result,
    extract_detail_data,
    download_document_tiff,
    extract_collateral_from_tiff,
    has_next_detail_record,
    click_next_detail_record
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('florida_scraper.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# Configuration
CONFIG = {
    'url': 'https://floridaucc.com/search',
    'max_records_per_term': None,  # None = get all records
    'download_dir': '/tmp',
    'enable_ocr': True,
    'max_retries': 3,  # Retry attempts for transient errors
    'retry_delay': 5,  # Seconds between retries
}


def read_search_terms_from_s3(bucket: str, prefix: str) -> List[str]:
    """
    Read search terms from S3 loan data files.

    TODO: Implement actual S3 file parsing based on your loan data format.
    This is a placeholder that needs to be customized to your specific S3 structure.

    Args:
        bucket: S3 bucket name
        prefix: S3 prefix/path to loan data files

    Returns:
        List of debtor names to search for
    """
    logger.info(f"Reading search terms from s3://{bucket}/{prefix}")

    try:
        s3 = boto3.client('s3')

        # TODO: Implement S3 reading logic
        logger.warning("S3 parsing not yet implemented - using placeholder data")
        return ['Johnson']  # Placeholder

    except ClientError as e:
        logger.error(f"Error reading from S3: {e}")
        raise


def scrape_search_term_with_retry(page, search_term: str, config: dict) -> tuple:
    """
    Scrape a search term with retry logic for transient errors.

    Args:
        page: Playwright page object
        search_term: Debtor name to search
        config: Configuration dict

    Returns:
        Tuple of (results list, records_scraped count, error message or None)
    """
    max_retries = config.get('max_retries', 3)
    retry_delay = config.get('retry_delay', 5)

    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"Attempt {attempt}/{max_retries} for search term: {search_term}")
            results, count = scrape_search_term(page, search_term, config)

            if results or count > 0:
                logger.info(f"✓ Successfully scraped '{search_term}': {count} records")
                return results, count, None
            else:
                logger.warning(f"No results found for '{search_term}'")
                return [], 0, "No results found"

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Attempt {attempt} failed for '{search_term}': {error_msg}")

            # Check if this is a transient error worth retrying
            transient_keywords = ['timeout', 'transient', 'connection', 'network']
            is_transient = any(keyword in error_msg.lower() for keyword in transient_keywords)

            if is_transient and attempt < max_retries:
                logger.info(f"Retrying in {retry_delay} seconds...")
                time.sleep(retry_delay)
            else:
                logger.error(f"✗ Failed to scrape '{search_term}' after {attempt} attempts")
                return [], 0, error_msg

    return [], 0, "Max retries exceeded"


def scrape_search_term(page, search_term: str, config: dict) -> tuple:
    """
    Scrape UCC records for a single search term.

    Args:
        page: Playwright page object
        search_term: Debtor name to search
        config: Configuration dict

    Returns:
        Tuple of (results list, records_scraped count)
    """
    logger.info(f"{'='*70}")
    logger.info(f"SEARCHING FOR: {search_term}")
    logger.info(f"{'='*70}")

    all_results = []

    # Navigate to search page
    logger.info(f"Navigating to {config['url']}...")
    page.goto(config['url'], wait_until='domcontentloaded')
    time.sleep(3)

    # Accept terms
    if not accept_terms(page):
        raise Exception("Failed to accept terms")

    # Fill and submit search form
    if not fill_florida_search_form(page, search_term):
        raise Exception("Failed to fill search form")

    # Wait for results table
    if not wait_for_search_results(page):
        raise Exception("Failed to load results table")

    # Click first result
    if not click_first_result(page):
        raise Exception("Failed to click first result")

    # Scrape detail records via pagination
    logger.info("Starting detail scraping process...")

    record_num = 1
    max_records = config.get('max_records_per_term')

    while True:
        logger.info(f"Processing record {record_num}...")

        # Check limit
        if max_records and record_num > max_records:
            logger.info(f"Reached max records limit ({max_records})")
            break

        try:
            # Extract detail data
            detail_data = extract_detail_data(page)

            if not detail_data:
                logger.warning("No data extracted from detail view")
                break

            # Download TIFF and extract collateral
            if detail_data.get('document_number'):
                doc_num = detail_data['document_number']

                # Download TIFF
                tiff_path = download_document_tiff(page, doc_num, save_dir=config['download_dir'])

                # OCR
                if tiff_path and config.get('enable_ocr'):
                    ocr_result = extract_collateral_from_tiff(tiff_path)

                    if ocr_result['success']:
                        detail_data['collateral'] = ocr_result['collateral']
                        detail_data['_ocr_success'] = True
                    else:
                        detail_data['_ocr_error'] = ocr_result.get('error')
                        detail_data['_ocr_success'] = False

                    # Clean up TIFF
                    try:
                        Path(tiff_path).unlink()
                    except:
                        pass

                detail_data['_tiff_downloaded'] = bool(tiff_path)

            # Add metadata
            detail_data['_search_term'] = search_term
            detail_data['_scraped_at'] = datetime.now().isoformat()

            all_results.append(detail_data)
            logger.info(f"✓ Record {record_num} extracted successfully")

            # Check for next record
            if has_next_detail_record(page):
                if max_records and record_num >= max_records:
                    logger.info(f"Reached max records limit ({max_records})")
                    break

                if click_next_detail_record(page):
                    record_num += 1
                    time.sleep(2)
                else:
                    logger.warning("Failed to navigate to next record")
                    break
            else:
                logger.info("No more records available")
                break

        except Exception as e:
            logger.error(f"Error on record {record_num}: {e}")
            break

    logger.info(f"Completed '{search_term}': {len(all_results)} records")
    return all_results, len(all_results)


def main():
    """Main entry point for Florida UCC scraper."""
    logger.info("="*70)
    logger.info("Florida UCC Scraper - Starting")
    logger.info("="*70)

    run_timestamp = datetime.now()

    # TODO: Replace with your actual S3 bucket and prefix
    # search_terms = read_search_terms_from_s3(
    #     bucket='your-bucket-name',
    #     prefix='loan-data/florida/'
    # )

    # For now, use hardcoded test terms
    logger.warning("Using hardcoded search terms - implement S3 reading for production")
    search_terms = ['Johnson']

    logger.info(f"Processing {len(search_terms)} search terms")
    for term in search_terms:
        logger.info(f"  - {term}")

    # Results tracking
    all_results = []
    term_summaries = []
    terms_succeeded = 0
    terms_failed = 0

    with sync_playwright() as p:
        # Launch browser
        logger.info("Launching browser...")
        browser = p.chromium.launch(
            headless=False,
            args=['--disable-blink-features=AutomationControlled']
        )

        context = browser.new_context(
            user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
            viewport={'width': 1920, 'height': 1080},
            locale='en-US',
            timezone_id='America/New_York',
            accept_downloads=True
        )

        for idx, search_term in enumerate(search_terms):
            logger.info(f"\n{'#'*70}")
            logger.info(f"SEARCH TERM {idx+1} of {len(search_terms)}: {search_term}")
            logger.info(f"{'#'*70}")

            # Create fresh page
            page = context.new_page()

            # Remove webdriver flag
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
            """)

            # Scrape with retry logic
            term_results, records_scraped, error = scrape_search_term_with_retry(
                page, search_term, CONFIG.copy()
            )

            # Close page
            page.close()

            # Track results
            if error:
                terms_failed += 1
                term_summaries.append({
                    'search_term': search_term,
                    'records_found': 0,
                    'error': error
                })
            else:
                terms_succeeded += 1
                term_summaries.append({
                    'search_term': search_term,
                    'records_found': len(term_results)
                })
                all_results.extend(term_results)

            # Delay between terms
            if idx < len(search_terms) - 1:
                time.sleep(2)

        # Close browser
        logger.info("Closing browser...")
        context.close()
        browser.close()

    # Summary
    logger.info("\n" + "="*70)
    logger.info("SCRAPING COMPLETE")
    logger.info("="*70)
    logger.info(f"Search terms processed: {len(search_terms)}")
    logger.info(f"Total records scraped: {len(all_results)}")
    logger.info(f"Successful: {terms_succeeded} | Failed: {terms_failed}")

    logger.info("\nPer-term breakdown:")
    for summary in term_summaries:
        if 'error' in summary:
            logger.info(f"  - {summary['search_term']}: FAILED ({summary['error']})")
        else:
            logger.info(f"  - {summary['search_term']}: {summary['records_found']} records")

    # Save results to JSON
    output_file = f"florida_ucc_results_{run_timestamp.strftime('%Y%m%d_%H%M%S')}.json"

    payload = {
        'run_metadata': {
            'run_timestamp': run_timestamp.isoformat(),
            'total_search_terms': len(search_terms),
            'total_records': len(all_results),
            'terms_succeeded': terms_succeeded,
            'terms_failed': terms_failed,
        },
        'config': CONFIG,
        'search_term_summaries': term_summaries,
        'results': all_results
    }

    with open(output_file, 'w') as f:
        json.dump(payload, f, indent=2)

    logger.info(f"\n✓ Results saved to: {output_file}")

    if all_results:
        logger.info(f"\nSample record (first result):")
        logger.info(json.dumps(all_results[0], indent=2)[:1500])

    return all_results


if __name__ == "__main__":
    main()
