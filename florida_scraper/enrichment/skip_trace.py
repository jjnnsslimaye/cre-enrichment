"""
BatchData Skip Trace Module

This module enriches loan records by looking up property owner contact information
using the BatchData Property Skip Trace API. It finds:
- Owner names
- Email addresses
- Phone numbers with reachability scores
- Standardized property addresses

Requires: Sunbiz data enrichment to have been run first (for addresses)
Cost: ~$0.07 per matched property
API: https://api.batchdata.com/api/v1/property/skip-trace
"""

import logging
import os
import requests
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv

from .base import EnrichmentModule

logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()


def parse_sunbiz_address(principal_address: Dict[str, Any]) -> Dict[str, str]:
    """
    Parse Sunbiz principal address into BatchData format.

    Args:
        principal_address: Dict with street, suite, city_state_zip fields

    Returns:
        Dict with street, city, state, zip for BatchData API

    Raises:
        ValueError: If address cannot be parsed
    """
    if not principal_address:
        raise ValueError("Principal address is None or empty")

    # Parse city_state_zip: "POMPANO BEACH, FL 33062"
    city_state_zip = principal_address.get('city_state_zip', '')
    if not city_state_zip:
        raise ValueError("Missing city_state_zip field")

    parts = city_state_zip.split(', ')

    if len(parts) != 2:
        raise ValueError(f"Could not parse city_state_zip: {city_state_zip}")

    city = parts[0]
    state_zip = parts[1].split(' ')

    if len(state_zip) < 1:
        raise ValueError(f"Could not parse state/zip: {parts[1]}")

    state = state_zip[0]
    zip_code = state_zip[1] if len(state_zip) > 1 else ''

    # Build street address (include suite if present)
    street = principal_address.get('street', '')
    if not street:
        raise ValueError("Missing street field")

    if principal_address.get('suite'):
        street = f"{street}, {principal_address['suite']}"

    return {
        'street': street,
        'city': city,
        'state': state,
        'zip': zip_code
    }


class SkipTrace(EnrichmentModule):
    """
    Enrichment module for skip tracing property owner contact information.

    Uses BatchData Property Skip Trace API to find owner contact details
    based on property addresses from Sunbiz corporate registrations.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize skip trace module.

        Args:
            config: Optional configuration dictionary
                - api_token (str): BatchData API token (default: from BATCH_DATA_KEY env var)
                - api_url (str): API endpoint URL (default: production endpoint)
                - skip_no_sunbiz (bool): Skip records without Sunbiz data (default: True)
        """
        super().__init__()

        self.config = config or {}

        # API Configuration
        self.api_token = self.config.get('api_token') or os.getenv('BATCH_DATA_KEY')
        if not self.api_token:
            raise ValueError("BatchData API token required. Set BATCH_DATA_KEY environment variable or pass api_token in config.")

        self.api_url = self.config.get('api_url', 'https://api.batchdata.com/api/v1/property/skip-trace')
        self.skip_no_sunbiz = self.config.get('skip_no_sunbiz', True)

        # Statistics
        self.stats = {
            'processed': 0,
            'skipped_no_sunbiz': 0,
            'skipped_no_address': 0,
            'api_calls': 0,
            'total_matches': 0,
            'total_no_matches': 0,
            'total_errors': 0,
            'total_cost': 0.0,
            'api_errors': 0
        }

        logger.info("SkipTrace module initialized:")
        logger.info(f"  - API URL: {self.api_url}")
        logger.info(f"  - API Token: {self.api_token[:20]}...")
        logger.info(f"  - Skip records without Sunbiz: {self.skip_no_sunbiz}")

    def process(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a loan record by skip tracing property addresses.

        Args:
            record: Loan record dictionary containing 'sunbiz_data' field

        Returns:
            Enriched record with 'skip_trace_data' field, or original record if lookup fails
        """
        self.stats['processed'] += 1

        doc_number = record.get('doc_number', 'UNKNOWN')
        borrowers = record.get('borrowers', 'UNKNOWN')

        # Check if record has Sunbiz data
        sunbiz_data = record.get('sunbiz_data')
        if not sunbiz_data:
            if self.skip_no_sunbiz:
                logger.info(f"Loan {doc_number}: No Sunbiz data, skipping skip trace")
                self.stats['skipped_no_sunbiz'] += 1
                return record
            else:
                logger.warning(f"Loan {doc_number}: No Sunbiz data available")
                record['skip_trace_data'] = None
                return record

        logger.info(f"Processing loan {doc_number}: Skip tracing {len(sunbiz_data)} borrower(s)")

        # Collect addresses to skip trace
        addresses_to_trace = []
        borrower_address_map = []  # Track which borrower each address belongs to

        for borrower_name, entity_data in sunbiz_data.items():
            if not entity_data:
                logger.info(f"  {borrower_name}: No entity data")
                continue

            principal_address = entity_data.get('principal_address')
            if not principal_address:
                logger.info(f"  {borrower_name}: No principal address")
                continue

            # Parse address to BatchData format
            try:
                bd_address = parse_sunbiz_address(principal_address)
                addresses_to_trace.append(bd_address)
                borrower_address_map.append({
                    'borrower_name': borrower_name,
                    'corporate_name': entity_data.get('corporate_name', borrower_name),
                    'original_address': principal_address.get('full_address', ''),
                    'parsed_address': bd_address
                })
                logger.info(f"  {borrower_name}: Prepared address for skip trace")

            except ValueError as e:
                logger.warning(f"  {borrower_name}: Could not parse address: {e}")
                continue

        # Check if we have any addresses to trace
        if not addresses_to_trace:
            logger.info(f"Loan {doc_number}: No valid addresses found for skip tracing")
            self.stats['skipped_no_address'] += 1
            record['skip_trace_data'] = None
            return record

        # Make API call
        try:
            logger.info(f"Calling BatchData API for {len(addresses_to_trace)} address(es)...")
            response = self._call_skip_trace_api(addresses_to_trace)

            # Parse results
            skip_trace_results = self._parse_api_response(response, borrower_address_map)

            # Add to record
            record['skip_trace_data'] = skip_trace_results

            # Log summary
            matches = skip_trace_results.get('summary', {}).get('match_count', 0)
            no_matches = skip_trace_results.get('summary', {}).get('no_match_count', 0)
            cost = skip_trace_results.get('summary', {}).get('cost', 0.0)

            logger.info(f"  ✓ Skip trace complete: {matches} match(es), {no_matches} no match(es), ${cost:.2f}")

            # Update stats
            self.stats['total_matches'] += matches
            self.stats['total_no_matches'] += no_matches
            self.stats['total_cost'] += cost

            return record

        except requests.exceptions.HTTPError as e:
            logger.error(f"  ✗ API HTTP Error for loan {doc_number}: {e}")
            logger.error(f"    Response: {e.response.text}")
            self.stats['api_errors'] += 1
            record['skip_trace_data'] = {
                'error': f"API HTTP Error: {e}",
                'error_response': e.response.text
            }
            return record

        except Exception as e:
            logger.error(f"  ✗ Error during skip trace for loan {doc_number}: {e}")
            self.stats['api_errors'] += 1
            record['skip_trace_data'] = {
                'error': str(e)
            }
            return record

    def _call_skip_trace_api(self, addresses: List[Dict[str, str]]) -> Dict[str, Any]:
        """
        Call BatchData Skip Trace API for one or more addresses.

        Args:
            addresses: List of address dicts with street, city, state, zip

        Returns:
            API response dict

        Raises:
            requests.exceptions.HTTPError: If API returns error status
            Exception: For other API errors
        """
        # Build request payload
        payload = {
            "requests": [{"propertyAddress": addr} for addr in addresses]
        }

        # Make API request
        headers = {
            'Authorization': f'Bearer {self.api_token}',
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }

        response = requests.post(
            self.api_url,
            headers=headers,
            json=payload,
            timeout=60
        )

        # Check for errors
        response.raise_for_status()

        self.stats['api_calls'] += 1

        return response.json()

    def _parse_api_response(self, response: Dict[str, Any],
                           borrower_address_map: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Parse BatchData API response into structured data.

        Args:
            response: Raw API response
            borrower_address_map: List mapping addresses to borrowers

        Returns:
            Structured skip trace results
        """
        results = response.get('results', {})
        persons = results.get('persons', [])
        meta = results.get('meta', {})
        results_meta = meta.get('results', {})

        # Extract summary statistics
        match_count = results_meta.get('matchCount', 0)
        no_match_count = results_meta.get('noMatchCount', 0)
        error_count = results_meta.get('errorCount', 0)
        cost = match_count * 0.07  # $0.07 per match

        # Update global stats
        self.stats['total_errors'] += error_count

        # Build results structure
        skip_trace_data = {
            'summary': {
                'match_count': match_count,
                'no_match_count': no_match_count,
                'error_count': error_count,
                'cost': cost,
                'request_id': meta.get('requestId', ''),
                'api_version': meta.get('apiVersion', '')
            },
            'persons': []
        }

        # Process each person result
        for i, person in enumerate(persons):
            person_meta = person.get('meta', {})
            matched = person_meta.get('matched', False)
            has_error = person_meta.get('error', False)

            # Get corresponding borrower info if available
            borrower_info = borrower_address_map[i] if i < len(borrower_address_map) else {}

            person_result = {
                'borrower_name': borrower_info.get('borrower_name', 'UNKNOWN'),
                'corporate_name': borrower_info.get('corporate_name', 'UNKNOWN'),
                'input_address': borrower_info.get('original_address', ''),
                'matched': matched,
                'error': has_error
            }

            if matched:
                # Extract owner information
                name = person.get('name', {})
                person_result['owner_name'] = {
                    'first': name.get('first', ''),
                    'last': name.get('last', '')
                }

                # Extract emails
                emails = person.get('emails', [])
                person_result['emails'] = [
                    email.get('email', '') for email in emails if email.get('email')
                ]

                # Extract phone numbers
                phones = person.get('phoneNumbers', [])
                person_result['phone_numbers'] = []

                for phone in phones:
                    person_result['phone_numbers'].append({
                        'number': phone.get('number', ''),
                        'type': phone.get('type', ''),
                        'carrier': phone.get('carrier', ''),
                        'reachable': phone.get('reachable', False),
                        'score': phone.get('score', ''),
                        'tcpa': phone.get('tcpa', False)
                    })

                # Extract standardized property address
                prop_addr = person.get('propertyAddress', {})
                person_result['standardized_address'] = {
                    'street': prop_addr.get('street', ''),
                    'city': prop_addr.get('city', ''),
                    'state': prop_addr.get('state', ''),
                    'zip': prop_addr.get('zip', ''),
                    'zip_plus4': prop_addr.get('zipPlus4', ''),
                    'formatted': f"{prop_addr.get('street', '')}, {prop_addr.get('city', '')}, {prop_addr.get('state', '')} {prop_addr.get('zip', '')}"
                }

                # Additional data flags
                person_result['litigator'] = person.get('litigator', False)
                person_result['bankruptcy'] = bool(person.get('bankruptcy'))
                person_result['dnc'] = bool(person.get('dnc'))
                person_result['involuntary_lien'] = bool(person.get('involuntaryLien'))

            skip_trace_data['persons'].append(person_result)

        return skip_trace_data

    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about skip trace processing.

        Returns:
            Dict of statistics
        """
        return self.stats.copy()

    def cleanup(self):
        """Clean up resources (no browser/persistent resources for this module)."""
        logger.info("SkipTrace cleanup complete")
        logger.info(f"  Total API calls: {self.stats['api_calls']}")
        logger.info(f"  Total matches: {self.stats['total_matches']}")
        logger.info(f"  Total cost: ${self.stats['total_cost']:.2f}")
