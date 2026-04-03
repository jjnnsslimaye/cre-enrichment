"""
US Census Geocoding Enrichment Module

This module enriches loan records by geocoding property addresses using the free
US Census Geocoding API. It adds geographic coordinates (lat/long) and standardized
address data for mapping and spatial analysis.

Geocodes both:
- Original mortgage property addresses (from legal_description or parcel data)
- Sunbiz principal business addresses

API: https://geocoding.geo.census.gov/geocoder/
Cost: Free, no API key required
Rate limit: Reasonable for batch processing (~1-2 requests/sec recommended)
"""

import logging
import time
import requests
from typing import Dict, Any, Optional, List
from urllib.parse import quote

from .base import EnrichmentModule

logger = logging.getLogger(__name__)


class Geocoding(EnrichmentModule):
    """
    Enrichment module for geocoding property and business addresses.

    Uses the US Census Geocoding API to convert addresses to geographic coordinates
    and standardized address formats.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize geocoding module.

        Args:
            config: Optional configuration dictionary
                - geocode_property_address (bool): Geocode mortgage property addresses (default: True)
                - geocode_sunbiz_addresses (bool): Geocode Sunbiz principal addresses (default: True)
                - request_delay (float): Delay between API requests in seconds (default: 0.5)
                - timeout (int): API request timeout in seconds (default: 10)
        """
        super().__init__()

        self.config = config or {}
        self.config.setdefault('geocode_property_address', True)
        self.config.setdefault('geocode_sunbiz_addresses', True)
        self.config.setdefault('request_delay', 0.5)  # Be nice to free API
        self.config.setdefault('timeout', 10)

        # Census API endpoint
        self.api_url = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"

        # Statistics
        self.stats = {
            'processed': 0,
            'property_addresses_geocoded': 0,
            'property_addresses_matched': 0,
            'property_addresses_failed': 0,
            'sunbiz_addresses_geocoded': 0,
            'sunbiz_addresses_matched': 0,
            'sunbiz_addresses_failed': 0,
            'api_errors': 0
        }

        logger.info("Geocoding module initialized:")
        logger.info(f"  - Geocode property addresses: {self.config['geocode_property_address']}")
        logger.info(f"  - Geocode Sunbiz addresses: {self.config['geocode_sunbiz_addresses']}")
        logger.info(f"  - Request delay: {self.config['request_delay']}s")

    def process(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a loan record by geocoding available addresses.

        Args:
            record: Loan record dictionary

        Returns:
            Enriched record with 'geocoding_data' field
        """
        self.stats['processed'] += 1

        doc_number = record.get('doc_number', 'UNKNOWN')

        geocoding_data = {
            'property_address': None,
            'sunbiz_addresses': {}
        }

        # 1. Geocode property address from mortgage record
        if self.config['geocode_property_address']:
            property_address = self._extract_property_address(record)
            if property_address:
                logger.info(f"Loan {doc_number}: Geocoding property address")
                geocoding_data['property_address'] = self._geocode_address(property_address)

                if geocoding_data['property_address']:
                    if geocoding_data['property_address'].get('matched'):
                        self.stats['property_addresses_matched'] += 1
                    else:
                        self.stats['property_addresses_failed'] += 1
                    self.stats['property_addresses_geocoded'] += 1
                else:
                    self.stats['property_addresses_failed'] += 1

        # 2. Geocode Sunbiz principal addresses
        if self.config['geocode_sunbiz_addresses']:
            sunbiz_data = record.get('sunbiz_data', {})
            if sunbiz_data:
                for borrower_name, entity_data in sunbiz_data.items():
                    if not entity_data:
                        continue

                    principal_address = entity_data.get('principal_address')
                    if principal_address and principal_address.get('full_address'):
                        address_str = principal_address['full_address']
                        logger.info(f"  Geocoding Sunbiz address for {borrower_name}")

                        geo_result = self._geocode_address(address_str)
                        geocoding_data['sunbiz_addresses'][borrower_name] = geo_result

                        if geo_result:
                            if geo_result.get('matched'):
                                self.stats['sunbiz_addresses_matched'] += 1
                            else:
                                self.stats['sunbiz_addresses_failed'] += 1
                            self.stats['sunbiz_addresses_geocoded'] += 1
                        else:
                            self.stats['sunbiz_addresses_failed'] += 1

        # Add geocoding data to record
        record['geocoding_data'] = geocoding_data

        return record

    def _extract_property_address(self, record: Dict[str, Any]) -> Optional[str]:
        """
        Extract property address from mortgage record.

        Tries to build address from available fields. For Florida mortgages,
        we might have legal_description, parcel_id, or other location data.

        Args:
            record: Loan record

        Returns:
            Address string if available, None otherwise
        """
        # Check if we have a legal description that looks like an address
        legal_desc = record.get('legal_description', '')
        if legal_desc and any(indicator in legal_desc.upper() for indicator in ['STREET', 'AVENUE', 'ROAD', 'BOULEVARD', 'DRIVE', 'LANE']):
            # Legal description might contain an address
            # Try to extract it (this is basic - could be improved)
            return legal_desc

        # Check skip trace data for standardized property address
        skip_trace = record.get('skip_trace_data', {})
        if skip_trace and 'persons' in skip_trace:
            persons = skip_trace['persons']
            for person in persons:
                if person.get('matched') and person.get('standardized_address'):
                    std_addr = person['standardized_address']
                    formatted = std_addr.get('formatted', '')
                    if formatted:
                        return formatted

        # For now, return None if we can't find a clear property address
        # In the future, we could parse parcel IDs to lookup addresses
        return None

    def _geocode_address(self, address: str) -> Optional[Dict[str, Any]]:
        """
        Geocode a single address using US Census Geocoding API.

        Args:
            address: Address string to geocode

        Returns:
            Dict with geocoding results or None on error
        """
        try:
            # Build API request
            params = {
                'address': address,
                'benchmark': 'Public_AR_Current',  # Current vintage
                'format': 'json'
            }

            # Make request
            response = requests.get(
                self.api_url,
                params=params,
                timeout=self.config['timeout']
            )

            # Rate limiting - be nice to free API
            time.sleep(self.config['request_delay'])

            # Check response
            response.raise_for_status()
            data = response.json()

            # Parse result
            result = data.get('result', {})
            address_matches = result.get('addressMatches', [])

            if not address_matches:
                logger.info(f"    No match found for: {address}")
                return {
                    'input_address': address,
                    'matched': False,
                    'match_quality': None,
                    'coordinates': None,
                    'standardized_address': None
                }

            # Take the first (best) match
            match = address_matches[0]
            coordinates = match.get('coordinates', {})
            matched_address = match.get('matchedAddress', '')

            logger.info(f"    ✓ Matched: {matched_address}")
            logger.info(f"      Coordinates: ({coordinates.get('y')}, {coordinates.get('x')})")

            return {
                'input_address': address,
                'matched': True,
                'match_quality': 'Match',  # Census API doesn't provide detailed quality scores
                'coordinates': {
                    'latitude': coordinates.get('y'),
                    'longitude': coordinates.get('x')
                },
                'standardized_address': {
                    'full': matched_address,
                    'components': match.get('addressComponents', {})
                },
                'tiger_line': {
                    'id': match.get('tigerLine', {}).get('tigerLineId'),
                    'side': match.get('tigerLine', {}).get('side')
                },
                'geography': match.get('geographies', {})
            }

        except requests.exceptions.Timeout:
            logger.warning(f"    ✗ Timeout geocoding: {address}")
            self.stats['api_errors'] += 1
            return None

        except requests.exceptions.RequestException as e:
            logger.error(f"    ✗ API error geocoding address: {e}")
            self.stats['api_errors'] += 1
            return None

        except Exception as e:
            logger.error(f"    ✗ Error processing geocoding response: {e}")
            self.stats['api_errors'] += 1
            return None

    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about geocoding processing.

        Returns:
            Dict of statistics
        """
        return self.stats.copy()

    def cleanup(self):
        """Clean up resources."""
        logger.info("Geocoding cleanup complete")
        logger.info(f"  Property addresses geocoded: {self.stats['property_addresses_geocoded']}")
        logger.info(f"  Property addresses matched: {self.stats['property_addresses_matched']}")
        logger.info(f"  Sunbiz addresses geocoded: {self.stats['sunbiz_addresses_geocoded']}")
        logger.info(f"  Sunbiz addresses matched: {self.stats['sunbiz_addresses_matched']}")
