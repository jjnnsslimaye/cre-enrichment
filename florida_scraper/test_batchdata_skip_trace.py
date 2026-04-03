"""Test script for BatchData Skip Trace API integration.

This script tests the skip trace functionality using addresses from our Sunbiz enriched data.
Cost: ~$0.07 per matched result.
"""

import requests
import json
import os
from typing import List, Dict, Any
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# API Configuration
BATCHDATA_API_URL = "https://api.batchdata.com/api/v1/property/skip-trace"
API_TOKEN = os.getenv('BATCH_DATA_KEY')


def parse_sunbiz_address(principal_address: Dict[str, Any]) -> Dict[str, str]:
    """
    Parse Sunbiz principal address into batchdata format.

    Args:
        principal_address: Dict with street, suite, city_state_zip fields

    Returns:
        Dict with street, city, state, zip for batchdata API
    """
    # Parse city_state_zip: "POMPANO BEACH, FL 33062"
    city_state_zip = principal_address['city_state_zip']
    parts = city_state_zip.split(', ')

    if len(parts) == 2:
        city = parts[0]
        state_zip = parts[1].split(' ')
        state = state_zip[0]
        zip_code = state_zip[1] if len(state_zip) > 1 else ''
    else:
        raise ValueError(f"Could not parse city_state_zip: {city_state_zip}")

    # Build street address (include suite if present)
    street = principal_address['street']
    if principal_address.get('suite'):
        street = f"{street}, {principal_address['suite']}"

    return {
        'street': street,
        'city': city,
        'state': state,
        'zip': zip_code
    }


def skip_trace_properties(addresses: List[Dict[str, str]], api_token: str) -> Dict[str, Any]:
    """
    Call BatchData Skip Trace API for one or more addresses.

    Args:
        addresses: List of address dicts with street, city, state, zip
        api_token: BatchData API token

    Returns:
        API response dict
    """
    # Build request payload
    payload = {
        "requests": [
            {"propertyAddress": addr} for addr in addresses
        ]
    }

    # Make API request
    headers = {
        'Authorization': f'Bearer {api_token}',
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }

    response = requests.post(
        BATCHDATA_API_URL,
        headers=headers,
        json=payload
    )

    # Check for errors
    response.raise_for_status()

    return response.json()


def print_skip_trace_results(response: Dict[str, Any]):
    """
    Pretty print skip trace results.

    Args:
        response: API response dict
    """
    print("="*70)
    print("SKIP TRACE RESULTS")
    print("="*70)

    # Status
    status = response.get('status', {})
    print(f"\nStatus: {status.get('text')} (Code: {status.get('code')})")

    # Metadata
    results = response.get('results', {})
    meta = results.get('meta', {})
    results_meta = meta.get('results', {})

    print(f"\nResults Summary:")
    print(f"  Request Count: {results_meta.get('requestCount', 0)}")
    print(f"  Match Count: {results_meta.get('matchCount', 0)} (billable)")
    print(f"  No Match Count: {results_meta.get('noMatchCount', 0)}")
    print(f"  Error Count: {results_meta.get('errorCount', 0)}")

    perf = meta.get('performance', {})
    print(f"\nPerformance:")
    print(f"  Total Request Time: {perf.get('totalRequestTime', 0)}ms")

    # Cost estimate
    match_count = results_meta.get('matchCount', 0)
    estimated_cost = match_count * 0.07
    print(f"\nEstimated Cost: ${estimated_cost:.2f} (${match_count} × $0.07)")

    # Person results
    persons = results.get('persons', [])

    if not persons:
        print("\n✗ No persons found")
        return

    for i, person in enumerate(persons, 1):
        print(f"\n{'='*70}")
        print(f"PERSON {i}")
        print(f"{'='*70}")

        # Name
        name = person.get('name', {})
        if name:
            print(f"\nName: {name.get('first', '')} {name.get('last', '')}")

        # Property Address (standardized by batchdata!)
        prop_addr = person.get('propertyAddress', {})
        if prop_addr:
            print(f"\nProperty Address (Standardized):")
            print(f"  {prop_addr.get('street', '')}")
            print(f"  {prop_addr.get('city', '')}, {prop_addr.get('state', '')} {prop_addr.get('zip', '')}")
            if prop_addr.get('zipPlus4'):
                print(f"  ZIP+4: {prop_addr.get('zipPlus4')}")

        # Emails
        emails = person.get('emails', [])
        if emails:
            print(f"\nEmails ({len(emails)}):")
            for email in emails:
                print(f"  - {email.get('email', 'N/A')}")
        else:
            print(f"\nEmails: None found")

        # Phone Numbers
        phones = person.get('phoneNumbers', [])
        if phones:
            print(f"\nPhone Numbers ({len(phones)}):")
            for phone in phones:
                number = phone.get('number', 'N/A')
                phone_type = phone.get('type', 'Unknown')
                carrier = phone.get('carrier', 'Unknown')
                score = phone.get('score', 'N/A')
                reachable = '✓' if phone.get('reachable') else '✗'
                tcpa = ' [TCPA]' if phone.get('tcpa') else ''
                print(f"  - {number} ({phone_type}) - Score: {score}, Reachable: {reachable}{tcpa}")
                print(f"    Carrier: {carrier}")
        else:
            print(f"\nPhone Numbers: None found")

        # Match status
        person_meta = person.get('meta', {})
        matched = person_meta.get('matched', False)
        error = person_meta.get('error', False)

        print(f"\nMatch Status:")
        print(f"  Matched: {matched}")
        print(f"  Error: {error}")


def main():
    """Test skip trace with addresses from Sunbiz data."""

    print("="*70)
    print("BATCHDATA SKIP TRACE API - TEST SCRIPT")
    print("="*70)

    # Check API token loaded from .env
    if not API_TOKEN:
        print("✗ API token not found in .env file (BATCH_DATA_KEY)")
        return

    print(f"\n✓ Using API token from .env: {API_TOKEN[:20]}...")

    print("\n" + "="*70)
    print("LOADING TEST ADDRESSES FROM SUNBIZ DATA")
    print("="*70)

    # Load a few addresses from 2017 Sunbiz data
    with open('enriched_loans_sunbiz_2017_20260319_015205.json', 'r') as f:
        data = json.load(f)

    loans = data.get('loans', [])

    # Collect test addresses
    test_cases = []

    for loan in loans[:5]:  # Test with first 5 loans that have Sunbiz data
        sunbiz_data = loan.get('sunbiz_data', {})
        if sunbiz_data:
            for borrower, entity_data in sunbiz_data.items():
                if entity_data and entity_data.get('principal_address'):
                    test_cases.append({
                        'borrower': borrower,
                        'corporate_name': entity_data['corporate_name'],
                        'principal_address': entity_data['principal_address']
                    })

                    if len(test_cases) >= 3:  # Limit to 3 for testing
                        break

        if len(test_cases) >= 3:
            break

    if not test_cases:
        print("✗ No addresses found in Sunbiz data")
        return

    print(f"\n✓ Found {len(test_cases)} addresses to test")

    # Show test addresses
    print("\n" + "="*70)
    print("TEST ADDRESSES")
    print("="*70)

    batchdata_addresses = []

    for i, case in enumerate(test_cases, 1):
        print(f"\n{i}. {case['borrower']}")
        print(f"   Corporate: {case['corporate_name']}")

        addr = case['principal_address']
        print(f"   Original Address: {addr['full_address']}")

        # Parse to batchdata format
        try:
            bd_addr = parse_sunbiz_address(addr)
            batchdata_addresses.append(bd_addr)

            print(f"   Parsed for API:")
            print(f"     Street: {bd_addr['street']}")
            print(f"     City: {bd_addr['city']}")
            print(f"     State: {bd_addr['state']}")
            print(f"     ZIP: {bd_addr['zip']}")
        except Exception as e:
            print(f"   ✗ Error parsing address: {e}")

    if not batchdata_addresses:
        print("\n✗ No addresses could be parsed")
        return

    # Confirm before making API call
    estimated_cost = len(batchdata_addresses) * 0.07
    print(f"\n{'='*70}")
    print(f"COST ESTIMATE: ${estimated_cost:.2f} (up to {len(batchdata_addresses)} × $0.07)")
    print(f"{'='*70}")
    print(f"\n✓ Auto-proceeding with API call for {len(batchdata_addresses)} address(es)...")

    # Make API call
    print("\n" + "="*70)
    print("CALLING BATCHDATA API...")
    print("="*70)

    try:
        response = skip_trace_properties(batchdata_addresses, API_TOKEN)

        # Print results
        print_skip_trace_results(response)

        # Save full response to file for inspection
        output_file = 'batchdata_test_response.json'
        with open(output_file, 'w') as f:
            json.dump(response, f, indent=2)

        print(f"\n{'='*70}")
        print(f"Full response saved to: {output_file}")
        print(f"{'='*70}")

    except requests.exceptions.HTTPError as e:
        print(f"\n✗ API Error: {e}")
        print(f"Response: {e.response.text}")
    except Exception as e:
        print(f"\n✗ Error: {e}")


if __name__ == "__main__":
    main()
