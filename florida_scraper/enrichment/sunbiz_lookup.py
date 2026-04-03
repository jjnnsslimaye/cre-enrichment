"""
Sunbiz Corporate Lookup Module

This module enriches loan records by searching the Florida Division of Corporations
database (sunbiz.org) for business entity details including:
- Principal business address
- Authorized persons (officers, directors, managers)
- Entity status and registration information

Website: https://search.sunbiz.org
"""

import logging
from typing import Dict, Any, List, Optional
from playwright.sync_api import Page, sync_playwright, TimeoutError as PlaywrightTimeoutError

from .base import EnrichmentModule

logger = logging.getLogger(__name__)


def normalize_business_name(name: str) -> str:
    """
    Normalize business name for comparison by removing formatting characters.

    This allows matching despite punctuation variations like:
    - "LLC" vs "L.L.C"
    - "INC" vs "I.N.C"
    - "LIM & COMPANY" vs "LIM AND COMPANY"
    - "HB 1000-18 LLC" vs "HB 1000-18 L.L.C"

    Args:
        name: Business name to normalize

    Returns:
        Normalized name for comparison
    """
    if not name:
        return ""

    # Convert to uppercase
    normalized = name.upper()

    # Remove periods and commas
    normalized = normalized.replace('.', '')
    normalized = normalized.replace(',', '')

    # Replace & with AND
    normalized = normalized.replace('&', 'AND')

    # Collapse multiple spaces to single space
    normalized = ' '.join(normalized.split())

    # Strip leading/trailing whitespace
    normalized = normalized.strip()

    return normalized


class SunbizLookup(EnrichmentModule):
    """
    Enrichment module for looking up business entity information from Florida Sunbiz.

    Searches the Florida Division of Corporations database for exact business name matches
    and extracts principal address and authorized person details.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize Sunbiz lookup module.

        Args:
            config: Optional configuration dictionary
                - headless (bool): Run browser in headless mode (default: True)
        """
        super().__init__()

        self.config = config or {}
        self.config.setdefault('headless', True)

        # Browser resources (initialized on first use)
        self.playwright = None
        self.browser = None
        self.context = None

        logger.info("SunbizLookup initialized:")
        logger.info(f"  - headless: {self.config['headless']}")

    def process(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a loan record by looking up borrower business information.

        Args:
            record: Loan record dictionary containing 'borrowers' field

        Returns:
            Enriched record with 'sunbiz_data' field, or original record if lookup fails
        """
        borrowers = record.get('borrowers', '')

        if not borrowers:
            logger.warning("Record has no borrowers field, skipping Sunbiz lookup")
            return record

        # Split borrowers (could be multiple separated by ', ')
        borrower_names = [b.strip() for b in borrowers.split(', ') if b.strip()]

        logger.info(f"Processing loan {record.get('doc_number', 'UNKNOWN')}: {len(borrower_names)} borrower(s)")

        # Ensure browser is initialized
        self._ensure_browser()

        # Create new page for this lookup
        page = self.context.new_page()

        try:
            sunbiz_results = {}

            for borrower_name in borrower_names:
                logger.info(f"  Searching Sunbiz for: {borrower_name}")

                try:
                    entity_data = self._search_and_extract(page, borrower_name)

                    if entity_data:
                        sunbiz_results[borrower_name] = entity_data
                        logger.info(f"    ✓ Found entity data for {borrower_name}")
                    else:
                        logger.info(f"    ⚠ No exact match found for {borrower_name}")
                        sunbiz_results[borrower_name] = None

                except Exception as e:
                    logger.error(f"    ✗ Error searching for {borrower_name}: {e}")
                    sunbiz_results[borrower_name] = None

            # Add sunbiz data to record
            if sunbiz_results:
                record['sunbiz_data'] = sunbiz_results
            else:
                record['sunbiz_data'] = None

            return record

        finally:
            # Always close the page
            page.close()

    def _ensure_browser(self):
        """Ensure browser is initialized."""
        if self.browser is None:
            logger.info("Initializing webkit browser for Sunbiz searches...")
            self.playwright = sync_playwright().start()
            # Use webkit (Safari engine) to avoid Cloudflare detection
            self.browser = self.playwright.webkit.launch(
                headless=self.config['headless']
            )
            self.context = self.browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                locale='en-US'
            )
            logger.info("✓ Browser initialized")

    def _search_and_extract(self, page: Page, business_name: str) -> Optional[Dict[str, Any]]:
        """
        Search for a business name and extract entity details.

        Args:
            page: Playwright Page object
            business_name: Business name to search for

        Returns:
            Dictionary with entity data, or None if no exact match found
        """
        try:
            # Navigate to search page
            page.goto('https://search.sunbiz.org/Inquiry/CorporationSearch/ByName',
                     wait_until='domcontentloaded', timeout=30000)
            page.wait_for_timeout(2000)

            # Fill search form
            search_input = page.locator('#SearchTerm')
            search_input.fill(business_name)

            # Submit search
            search_btn = page.locator('input[type="submit"]')
            search_btn.click()
            page.wait_for_timeout(4000)

            # Find exact match in results
            # Normalize the search term for comparison
            normalized_search = normalize_business_name(business_name)

            rows = page.locator('table tbody tr').all()

            for row in rows:
                cells = row.locator('td').all()
                if len(cells) >= 3:
                    corporate_name = cells[0].text_content().strip()
                    document_number = cells[1].text_content().strip()
                    status = cells[2].text_content().strip()

                    # Normalize both names for comparison
                    normalized_result = normalize_business_name(corporate_name)

                    # Check for exact match using normalized names
                    if normalized_result == normalized_search:
                        logger.info(f"    ✓ Exact match found: {document_number} ({status})")
                        logger.info(f"      Original: '{corporate_name}' matched '{business_name}'")

                        # Click through to detail page
                        link = cells[0].locator('a').first
                        link.click()
                        page.wait_for_timeout(3000)

                        # Extract data from detail page
                        entity_data = {
                            'corporate_name': corporate_name,
                            'document_number': document_number,
                            'status': status,
                            'principal_address': self._extract_principal_address(page),
                            'authorized_persons': self._extract_authorized_persons(page)
                        }

                        return entity_data

            # No exact match found
            return None

        except PlaywrightTimeoutError as e:
            logger.error(f"    ✗ Timeout during Sunbiz search: {e}")
            return None
        except Exception as e:
            logger.error(f"    ✗ Error during Sunbiz search: {e}")
            return None

    def _extract_principal_address(self, page: Page) -> Optional[Dict[str, Any]]:
        """
        Extract principal address from entity detail page.

        Args:
            page: Playwright Page object on detail page

        Returns:
            Dictionary with address fields, or None if not found
        """
        try:
            # Look for "Principal Address" header
            principal_header = page.locator('text="Principal Address"').first

            if not principal_header.is_visible(timeout=5000):
                return None

            # Get the parent container
            parent = principal_header.locator('..').locator('..')
            section_text = parent.text_content()
            lines = [line.strip() for line in section_text.split('\n') if line.strip()]

            # Find "Principal Address" in lines
            try:
                idx = lines.index("Principal Address")
            except ValueError:
                return None

            # Collect address lines until we hit a stopper
            section_headers = [
                "Mailing Address",
                "Registered Agent Name & Address",
                "Authorized Person(s) Detail"
            ]
            address_lines = []

            for line in lines[idx + 1:]:
                # Stop if we hit "Changed:" or a section header
                if line.startswith("Changed:") or line in section_headers:
                    break
                address_lines.append(line)

            if len(address_lines) == 0:
                return None

            # Parse based on number of lines
            result = {}

            if len(address_lines) == 2:
                # 2 lines: [street] + [city, state zip]
                result['street'] = address_lines[0]
                result['suite'] = None
                result['city_state_zip'] = address_lines[1]
                result['full_address'] = f"{address_lines[0]}, {address_lines[1]}"

            elif len(address_lines) == 3:
                # 3 lines: [street] + [suite/unit] + [city, state zip]
                result['street'] = address_lines[0]
                result['suite'] = address_lines[1]
                result['city_state_zip'] = address_lines[2]
                result['full_address'] = f"{address_lines[0]}, {address_lines[1]}, {address_lines[2]}"

            else:
                # Unexpected format - join everything
                result['street'] = address_lines[0]
                result['suite'] = None
                result['city_state_zip'] = address_lines[-1]
                result['full_address'] = ", ".join(address_lines)

            return result

        except Exception as e:
            logger.error(f"    ✗ Error extracting principal address: {e}")
            return None

    def _extract_authorized_persons(self, page: Page) -> List[Dict[str, str]]:
        """
        Extract authorized persons (officers, directors, managers) from detail page.

        Args:
            page: Playwright Page object on detail page

        Returns:
            List of dictionaries with name and title
        """
        try:
            # Get full page content
            section_text = page.text_content('body')
            lines = [line.strip() for line in section_text.split('\n') if line.strip()]

            persons = []

            # Find all lines starting with "Title"
            for i, line in enumerate(lines):
                if line.startswith("Title"):
                    # Get the next non-empty line (the name)
                    if i + 1 < len(lines):
                        name_line = lines[i + 1]

                        # Filter for person names (contains comma, indicating "LASTNAME, FIRSTNAME" format)
                        # Skip company names (LLC/INC/CORP patterns)
                        if (',' in name_line and
                            not name_line.endswith('LLC') and
                            not name_line.endswith('INC') and
                            not name_line.endswith('CORP')):
                            persons.append({
                                'name': name_line,
                                'title': line
                            })

            return persons

        except Exception as e:
            logger.error(f"    ✗ Error extracting authorized persons: {e}")
            return []

    def cleanup(self):
        """Clean up browser resources."""
        if self.context:
            self.context.close()
            logger.info("Browser context closed")

        if self.browser:
            self.browser.close()
            logger.info("Browser closed")

        if self.playwright:
            self.playwright.stop()
            logger.info("Playwright stopped")
