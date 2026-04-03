"""
Florida UCC Scraper Helper Functions

This module contains all Florida-specific scraping logic for the Florida UCC website.
Website: https://floridaucc.com/search
"""

import time
import os
import pytesseract
from PIL import Image
from playwright.sync_api import Page, Download


def accept_terms(page: Page) -> bool:
    """
    Accept terms and conditions on initial page load.

    Args:
        page: Playwright Page object

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        print("  Accepting terms...")

        # Check terms checkbox
        checkbox = page.locator('input[type="checkbox"]').first
        if checkbox.is_visible(timeout=5000):
            checkbox.check()
            time.sleep(1)
        else:
            print("  ⚠ Terms checkbox not found - may already be accepted")
            return True

        # Click Next button
        next_btn = page.locator('button:has-text("Next")').first
        if next_btn.is_visible():
            next_btn.click()
            time.sleep(3)
            print("  ✓ Terms accepted")
            return True
        else:
            print("  ⚠ Next button not found")
            return False

    except Exception as e:
        print(f"  ✗ Error accepting terms: {e}")
        return False


def fill_florida_search_form(page: Page, debtor_name: str) -> bool:
    """
    Fill Florida UCC search form with debtor name.
    Handles React dropdowns for Search Type and Search Option.

    Args:
        page: Playwright Page object
        debtor_name: Name to search for

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        print(f"  Filling search form for: {debtor_name}")

        # Set Search Type to "Organization Debtor Name"
        print("    Setting Search Type...")
        search_type = page.locator('div:has(> input[name="searchOptionType"])').first
        if search_type.is_visible(timeout=5000):
            search_type.click()
            time.sleep(2)

            menu = page.locator('[role="listbox"]').first
            if menu.is_visible():
                option = menu.locator('text="Organization Debtor Name"').first
                option.click()
                time.sleep(2)
                print("    ✓ Search Type set")
        else:
            print("    ⚠ Search Type dropdown not found")
            return False

        # Set Search Option to "Filed/Lapsed Compact Organization Debtor Name List"
        print("    Setting Search Option...")
        search_option = page.locator('div:has(> input[name="searchOptionSubOption"])').first
        if search_option.is_visible():
            search_option.click()
            time.sleep(2)

            option = page.locator('text="Filed/Lapsed Compact Organization Debtor Name List"').first
            option.click()
            time.sleep(2)
            print("    ✓ Search Option set")
        else:
            print("    ⚠ Search Option dropdown not found")
            return False

        # Check/Set Result Set to "Standard search logic"
        print("    Checking Result Set...")
        result_set_input = page.locator('input[name="searchCategory"]').first
        if result_set_input.is_visible():
            current_value = result_set_input.get_attribute('value')
            if current_value == 'Standard':
                print("    ✓ Result Set already set to Standard search logic")
            else:
                # Need to change it
                result_set = page.locator('div:has(> input[name="searchCategory"])').first
                result_set.click()
                time.sleep(2)

                option = page.locator('[role="option"]:has-text("Standard search logic")').first
                option.click()
                time.sleep(2)
                print("    ✓ Result Set set to Standard search logic")
        else:
            print("    ⚠ Result Set field not found")
            return False

        # Fill debtor name input
        print(f"    Filling debtor name: {debtor_name}")
        debtor_input = page.locator('input[placeholder*="Organization Name"], input[name="keyword"]').first
        if debtor_input.is_visible():
            debtor_input.fill(debtor_name)
            time.sleep(1)

            # Submit via Enter key
            debtor_input.press('Enter')
            print("    ✓ Search submitted")
            return True
        else:
            print("    ⚠ Debtor name input field not found")
            return False

    except Exception as e:
        print(f"  ✗ Error filling search form: {e}")
        return False


def wait_for_search_results(page: Page, timeout: int = 90000) -> bool:
    """
    Wait for search results table to load.

    Args:
        page: Playwright Page object
        timeout: Timeout in milliseconds (default 90 seconds)

    Returns:
        bool: True if table loaded, False otherwise
    """
    try:
        print("  Waiting for search results table...")
        page.wait_for_selector('table', timeout=timeout)
        time.sleep(3)
        print("  ✓ Results table loaded")
        return True

    except Exception as e:
        print(f"  ✗ Results table failed to load: {e}")

        # Check for error messages
        body_text = page.locator('body').text_content()
        if 'error' in body_text.lower() or 'failure' in body_text.lower():
            print("  ⚠ Error message detected on page")

        return False


def click_first_result(page: Page) -> bool:
    """
    Click first row in search results table to open detail view.
    Note: Entire row is clickable, not individual cells.

    Args:
        page: Playwright Page object

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        print("  Clicking first result...")

        table = page.locator('table').first
        first_row = table.locator('tbody tr').first

        # Get preview of what we're clicking
        cells = first_row.locator('td').all()
        if len(cells) >= 2:
            name = cells[0].text_content().strip()
            ucc_num = cells[1].text_content().strip()
            print(f"    Opening: {name} / {ucc_num}")

        first_row.click()
        time.sleep(5)
        print("  ✓ Detail view opened")
        return True

    except Exception as e:
        print(f"  ✗ Error clicking first result: {e}")
        return False


def extract_detail_data(page: Page) -> dict:
    """
    Extract all detail data from Florida UCC detail view.

    The detail view uses Material-UI grid structure where:
    - Headers are in one MuiGrid container (5 children)
    - Values are in the next sibling MuiGrid container (5 children)
    - Secured/Debtor parties are in a larger grid with 14 children

    Args:
        page: Playwright Page object

    Returns:
        dict: Extracted detail data with keys:
            - Status
            - Date Filed
            - Expires
            - Filings Completed Through
            - Summary For Filing
            - secured_parties: list of dicts with 'raw' key
            - debtor_parties: list of dicts with 'raw' key
            - document_number: the document number button text
    """
    print("\n  Extracting detail data...")

    detail_data = {}

    try:
        # Extract top 5 fields from grid structure
        grids = page.locator('[class*="MuiGrid"]').all()

        for grid in grids:
            if grid.is_visible():
                children = grid.locator('> *').all()

                # Look for header grid with exactly 5 children
                if len(children) == 5:
                    texts = [child.text_content().strip() for child in children if child.is_visible()]

                    # Check if this is our header grid
                    if texts == ['Status', 'Date Filed', 'Expires', 'Filings Completed Through', 'Summary For Filing']:
                        print("    ✓ Found header grid")

                        # Get next sibling grid (values)
                        next_sibling = grid.locator('xpath=following-sibling::*[1]').first
                        if next_sibling.is_visible():
                            value_children = next_sibling.locator('> *').all()

                            if len(value_children) == 5:
                                print("    ✓ Found value grid")

                                # Extract values by index
                                field_names = ['Status', 'Date Filed', 'Expires', 'Filings Completed Through', 'Summary For Filing']
                                for i, field_name in enumerate(field_names):
                                    if i < len(value_children):
                                        value = value_children[i].text_content().strip()
                                        detail_data[field_name] = value
                        break

        # Extract Secured Parties
        print("    Extracting Secured Parties...")
        secured_extracted = False

        main_grids = [g for g in grids if g.is_visible()]

        for grid in main_grids:
            if secured_extracted:
                break

            children = grid.locator('> *').all()

            for i, child in enumerate(children):
                if child.is_visible():
                    text = child.text_content().strip()

                    if 'Secured Parties' in text and 'Current Secured Parties' in text:
                        print("      ✓ Found Secured Parties section")

                        secured_parties = []

                        # Collect party data from children after this section
                        for j in range(i+1, len(children)):
                            child_text = children[j].text_content().strip()

                            # Stop at Debtor Parties section
                            if 'Debtor Parties' in child_text:
                                break

                            # Skip header
                            if child_text == "Name & Address":
                                continue

                            # Collect party data
                            if child_text and len(child_text) > 10:
                                secured_parties.append({'raw': child_text})

                        if secured_parties:
                            detail_data['secured_parties'] = secured_parties
                            secured_extracted = True
                            print(f"      Found {len(secured_parties)} secured parties")
                        break

        # Extract Debtor Parties
        print("    Extracting Debtor Parties...")
        debtor_extracted = False

        for grid in main_grids:
            if debtor_extracted:
                break

            children = grid.locator('> *').all()

            for i, child in enumerate(children):
                if child.is_visible():
                    text = child.text_content().strip()

                    if 'Debtor Parties' in text and 'Current Debtor Parties' in text:
                        print("      ✓ Found Debtor Parties section")

                        debtor_parties = []

                        # Collect party data from children after this section
                        for j in range(i+1, len(children)):
                            child_text = children[j].text_content().strip()

                            # Skip header
                            if child_text == "Name & Address":
                                continue

                            # Stop at next section
                            if any(keyword in child_text for keyword in ['Filing Events', 'Document Images', 'Document Number', 'Type']):
                                break

                            # Collect party data
                            if child_text and len(child_text) > 10:
                                debtor_parties.append({'raw': child_text})

                        if debtor_parties:
                            detail_data['debtor_parties'] = debtor_parties
                            debtor_extracted = True
                            print(f"      Found {len(debtor_parties)} debtor parties")
                        break

        # Extract Document Number button text
        print("    Extracting Document Number...")
        doc_num_label = page.locator('text="Document Number"').first
        if doc_num_label.is_visible():
            parent = doc_num_label.locator('xpath=ancestor::div[3]').first
            buttons = parent.locator('button').all()

            for btn in buttons:
                if btn.is_visible():
                    btn_text = btn.text_content().strip()
                    if btn_text and len(btn_text) > 5:
                        detail_data['document_number'] = btn_text
                        print(f"      ✓ Document Number: {btn_text}")
                        break

        print(f"  ✓ Extracted {len(detail_data)} fields")
        return detail_data

    except Exception as e:
        print(f"  ✗ Error extracting detail data: {e}")
        return detail_data


def download_document_tiff(page: Page, document_number: str, save_dir: str = "/tmp") -> str:
    """
    Download TIFF document by clicking Document Number button.

    Args:
        page: Playwright Page object
        document_number: The document number to download
        save_dir: Directory to save the TIFF file (default: /tmp)

    Returns:
        str: Path to saved TIFF file, or empty string if download failed
    """
    try:
        print(f"  Downloading TIFF for document: {document_number}")

        # Find Document Number button
        doc_num_label = page.locator('text="Document Number"').first
        if not doc_num_label.is_visible():
            print("    ⚠ Document Number label not found")
            return ""

        parent = doc_num_label.locator('xpath=ancestor::div[3]').first
        buttons = parent.locator('button').all()

        for btn in buttons:
            if btn.is_visible():
                btn_text = btn.text_content().strip()

                if btn_text == document_number:
                    # Set up download listener
                    with page.expect_download(timeout=10000) as download_info:
                        btn.click()
                        time.sleep(2)

                    download = download_info.value

                    # Save the file
                    save_path = os.path.join(save_dir, f"ucc_{document_number}.tif")
                    download.save_as(save_path)

                    # Verify file exists
                    if os.path.exists(save_path):
                        file_size = os.path.getsize(save_path)
                        print(f"    ✓ Downloaded: {save_path} ({file_size/1024:.2f} KB)")
                        return save_path
                    else:
                        print(f"    ⚠ File not found after download: {save_path}")
                        return ""

        print("    ⚠ Document Number button not found")
        return ""

    except Exception as e:
        print(f"  ✗ Error downloading TIFF: {e}")
        return ""


def extract_collateral_from_tiff(tiff_path: str) -> dict:
    """
    OCR a TIFF file and extract the Collateral section.

    Args:
        tiff_path: Path to TIFF file

    Returns:
        dict: Result with keys:
            - success: bool
            - collateral: str (if successful)
            - full_ocr_text: str (full OCR text)
            - error: str (if failed)
    """
    try:
        print(f"  Running OCR on: {tiff_path}")

        # Open the TIFF image
        image = Image.open(tiff_path)

        # Run OCR
        text = pytesseract.image_to_string(image)
        print(f"    ✓ OCR completed ({len(text)} characters)")

        # Look for Collateral section
        collateral_keywords = [
            'COLLATERAL',
            'Collateral',
            'collateral',
            'DESCRIPTION OF COLLATERAL',
            'Description of Collateral'
        ]

        # Split into lines for parsing
        lines = text.split('\n')

        for i, line in enumerate(lines):
            # Check if this line contains a collateral keyword
            if any(keyword in line for keyword in collateral_keywords):
                print(f"    ✓ Found Collateral section at line {i}")

                # End section keywords
                end_keywords = [
                    'FILING OFFICER',
                    'Filing Officer',
                    'SECURED PARTY',
                    'Secured Party',
                    'DEBTOR',
                    'Debtor',
                    'AMENDMENT',
                    'Amendment',
                    'UCC FINANCING STATEMENT',
                    'Page'
                ]

                # Collect lines after the header
                collateral_lines = []
                for j in range(i+1, len(lines)):
                    line_text = lines[j].strip()

                    # Stop if we hit another section
                    if any(keyword in line_text for keyword in end_keywords):
                        break

                    # Add non-empty lines
                    if line_text:
                        collateral_lines.append(line_text)

                collateral_text = '\n'.join(collateral_lines)

                if collateral_text:
                    print(f"    ✓ Extracted {len(collateral_text)} characters of collateral data")
                    return {
                        'success': True,
                        'collateral': collateral_text,
                        'full_ocr_text': text
                    }

        # Collateral section not found
        print("    ⚠ Collateral section not found in OCR text")
        return {
            'success': False,
            'error': 'Collateral section not found',
            'full_ocr_text': text
        }

    except Exception as e:
        print(f"  ✗ Error during OCR: {e}")
        return {
            'success': False,
            'error': str(e)
        }


def has_next_detail_record(page: Page) -> bool:
    """
    Check if there is a Next button in the detail view.

    Args:
        page: Playwright Page object

    Returns:
        bool: True if Next button exists and is enabled
    """
    try:
        # Look for Next button (not disabled)
        next_btn = page.locator('button:has-text("Next"):not([disabled])').first
        return next_btn.is_visible(timeout=2000)
    except:
        return False


def click_next_detail_record(page: Page) -> bool:
    """
    Click Next button in detail view to navigate to next record.

    Args:
        page: Playwright Page object

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        next_btn = page.locator('button:has-text("Next"):not([disabled])').first
        if next_btn.is_visible():
            next_btn.click()
            time.sleep(3)
            print("  ✓ Navigated to next record")
            return True
        else:
            print("  ⚠ Next button not found or disabled")
            return False
    except Exception as e:
        print(f"  ✗ Error clicking Next: {e}")
        return False
