"""UCC cross-reference enrichment module."""
import time
import logging
from typing import Dict, Any, List, Optional
from pathlib import Path
from playwright.sync_api import Page, Browser, sync_playwright

from .base import EnrichmentModule
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))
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

logger = logging.getLogger(__name__)


class UCCCrossReference(EnrichmentModule):
    """Cross-reference borrowers with Florida UCC filings.

    For each borrower in the loan record, searches the Florida UCC
    database and enriches the record with UCC filing information.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize the UCC cross-reference module.

        Args:
            config: Optional configuration dict:
                - max_records_per_borrower: Max UCC records to retrieve per borrower (None = all)
                - enable_ocr: Whether to download TIFFs and extract collateral (default: True)
                - download_dir: Directory for temporary TIFF downloads (default: /tmp)
                - headless: Run browser in headless mode (default: False)
        """
        default_config = {
            'url': 'https://floridaucc.com/search',
            'max_records_per_borrower': None,
            'enable_ocr': True,
            'download_dir': '/tmp',
            'headless': False,
        }
        merged_config = {**default_config, **(config or {})}
        super().__init__(config=merged_config)

        self.total_processed = 0
        self.total_with_ucc = 0
        self.total_without_ucc = 0
        self.total_borrowers_searched = 0
        self.total_ucc_records_found = 0

        # Browser will be initialized when first needed
        self.playwright = None
        self.browser = None
        self.context = None

        logger.info(f"UCCCrossReference initialized:")
        logger.info(f"  - max_records_per_borrower: {self.config['max_records_per_borrower']}")
        logger.info(f"  - enable_ocr: {self.config['enable_ocr']}")
        logger.info(f"  - headless: {self.config['headless']}")

    def _ensure_browser(self):
        """Ensure browser is initialized."""
        if self.browser is None:
            logger.info("Initializing browser for UCC searches...")
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(
                headless=self.config['headless'],
                args=['--disable-blink-features=AutomationControlled']
            )
            self.context = self.browser.new_context(
                user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
                viewport={'width': 1920, 'height': 1080},
                locale='en-US',
                timezone_id='America/New_York',
                accept_downloads=True
            )
            logger.info("✓ Browser initialized")

    def _close_browser(self):
        """Close browser resources."""
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
        logger.info("Browser closed")

    def search_ucc_for_borrower(self, page: Page, borrower_name: str) -> List[Dict[str, Any]]:
        """Search UCC database for a single borrower.

        Args:
            page: Playwright page object
            borrower_name: Borrower name to search (e.g., "JOHNSON,ADAM")

        Returns:
            List of UCC records found (empty list if no results)
        """
        logger.info(f"  Searching UCC for: {borrower_name}")

        try:
            # Navigate to search page
            page.goto(self.config['url'], wait_until='domcontentloaded')
            time.sleep(3)

            # Accept terms
            if not accept_terms(page):
                logger.warning(f"    Failed to accept terms for {borrower_name}")
                return []

            # Fill and submit search form
            if not fill_florida_search_form(page, borrower_name):
                logger.warning(f"    Failed to fill search form for {borrower_name}")
                return []

            # Wait for results table
            if not wait_for_search_results(page):
                logger.info(f"    No UCC results found for {borrower_name}")
                return []

            # Click first result
            if not click_first_result(page):
                logger.warning(f"    Failed to click first result for {borrower_name}")
                return []

            # Scrape detail records via pagination
            logger.info(f"    Extracting UCC records...")
            ucc_records = []
            record_num = 1
            max_records = self.config.get('max_records_per_borrower')

            while True:
                # Check limit
                if max_records and record_num > max_records:
                    logger.info(f"    Reached max records limit ({max_records})")
                    break

                try:
                    # Extract detail data
                    detail_data = extract_detail_data(page)

                    if not detail_data:
                        logger.warning(f"    No data extracted from record {record_num}")
                        break

                    # Download TIFF and extract collateral
                    if detail_data.get('document_number') and self.config.get('enable_ocr'):
                        doc_num = detail_data['document_number']
                        tiff_path = download_document_tiff(
                            page, doc_num,
                            save_dir=self.config['download_dir']
                        )

                        if tiff_path:
                            detail_data['_tiff_downloaded'] = True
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
                        else:
                            detail_data['_tiff_downloaded'] = False

                    ucc_records.append(detail_data)

                    # Check for next record
                    if has_next_detail_record(page):
                        if max_records and record_num >= max_records:
                            break

                        if click_next_detail_record(page):
                            record_num += 1
                            time.sleep(2)
                        else:
                            break
                    else:
                        break

                except Exception as e:
                    logger.error(f"    Error extracting record {record_num}: {e}")
                    break

            logger.info(f"    ✓ Found {len(ucc_records)} UCC record(s) for {borrower_name}")
            return ucc_records

        except Exception as e:
            logger.error(f"    Error searching UCC for {borrower_name}: {e}")
            return []

    def process(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Enrich loan record with UCC cross-reference data.

        Args:
            record: Loan record to enrich

        Returns:
            Enriched record with UCC data added
        """
        self.total_processed += 1

        borrowers_field = record.get('borrowers')
        if not borrowers_field:
            logger.debug(f"No borrowers field in record: doc_number={record.get('doc_number')}")
            self.total_without_ucc += 1
            return record

        # Split borrowers on ", " to handle multiple borrowers
        borrower_names = [name.strip() for name in borrowers_field.split(', ')]
        logger.info(f"Processing loan {record.get('doc_number')}: {len(borrower_names)} borrower(s)")

        # Ensure browser is ready
        self._ensure_browser()

        # Search UCC for each borrower
        ucc_results = {}
        for borrower_name in borrower_names:
            self.total_borrowers_searched += 1

            # Create fresh page for each search
            page = self.context.new_page()
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
            """)

            # Search UCC
            borrower_ucc_records = self.search_ucc_for_borrower(page, borrower_name)

            # Store results
            if borrower_ucc_records:
                ucc_results[borrower_name] = borrower_ucc_records
                self.total_ucc_records_found += len(borrower_ucc_records)

            # Close page
            page.close()

        # Add UCC results to record
        if ucc_results:
            record['ucc_filings'] = ucc_results
            self.total_with_ucc += 1
            logger.info(f"  ✓ Enriched with UCC data: {sum(len(v) for v in ucc_results.values())} total filings")
        else:
            record['ucc_filings'] = None
            self.total_without_ucc += 1
            logger.info(f"  No UCC filings found")

        return record

    def get_stats(self) -> Dict[str, Any]:
        """Get UCC cross-reference statistics.

        Returns:
            Dict with processing statistics
        """
        return {
            'module': self.name,
            'total_processed': self.total_processed,
            'total_with_ucc': self.total_with_ucc,
            'total_without_ucc': self.total_without_ucc,
            'total_borrowers_searched': self.total_borrowers_searched,
            'total_ucc_records_found': self.total_ucc_records_found,
            'avg_ucc_per_loan': f"{(self.total_ucc_records_found / self.total_processed):.2f}" if self.total_processed > 0 else "N/A"
        }

    def cleanup(self):
        """Cleanup resources (close browser)."""
        self._close_browser()
