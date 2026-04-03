"""Test script to verify S3 reading function extracts borrower names correctly."""
import json
import logging
from typing import List
import boto3
from botocore.exceptions import ClientError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def read_search_terms_from_s3(bucket: str, prefixes: List[str]) -> List[str]:
    """
    Read search terms (borrower last names) from S3 loan data files.

    Reads mortgage data from both yearly and daily partitions, extracts
    unique borrower last names for UCC searches.

    Args:
        bucket: S3 bucket name
        prefixes: List of S3 prefixes to read from (e.g., yearly and daily partitions)

    Returns:
        List of unique debtor last names to search for
    """
    logger.info(f"Reading search terms from s3://{bucket}/")
    logger.info(f"Prefixes to process: {prefixes}")

    try:
        # Use default AWS credential chain
        s3 = boto3.client('s3')
        all_last_names = set()
        total_records = 0
        files_processed = 0

        for prefix in prefixes:
            logger.info(f"\nProcessing prefix: {prefix}")

            # List all JSON files in this prefix
            paginator = s3.get_paginator('list_objects_v2')
            pages = paginator.paginate(Bucket=bucket, Prefix=prefix)

            for page in pages:
                if 'Contents' not in page:
                    logger.warning(f"No files found in s3://{bucket}/{prefix}")
                    continue

                for obj in page['Contents']:
                    key = obj['Key']

                    # Skip directories and non-JSON files
                    if key.endswith('/') or not key.endswith('.json'):
                        continue

                    logger.info(f"  Reading file: {key}")

                    # Download and parse JSON file
                    try:
                        file_obj = s3.get_object(Bucket=bucket, Key=key)
                        data = json.loads(file_obj['Body'].read())

                        # Expect a list of mortgage records
                        if not isinstance(data, list):
                            logger.warning(f"    Unexpected data format (not a list): {key}")
                            continue

                        file_records = len(data)
                        total_records += file_records
                        files_processed += 1

                        # Extract borrower last names
                        for record in data:
                            borrowers = record.get('borrowers')
                            if not borrowers:
                                continue

                            # Borrowers can be comma-separated for multiple names
                            # Format: "LASTNAME,FIRSTNAME, LASTNAME2,FIRSTNAME2"
                            # We want to extract unique last names
                            names = borrowers.split(', ')
                            for name in names:
                                if ',' in name:
                                    last_name = name.split(',')[0].strip()
                                    if last_name:
                                        all_last_names.add(last_name)

                        logger.info(f"    ✓ Processed {file_records} records")

                    except Exception as e:
                        logger.error(f"    Error processing file {key}: {e}")
                        continue

        logger.info(f"\n{'='*70}")
        logger.info(f"S3 READING COMPLETE")
        logger.info(f"{'='*70}")
        logger.info(f"Files processed: {files_processed}")
        logger.info(f"Total mortgage records: {total_records}")
        logger.info(f"Unique borrower last names: {len(all_last_names)}")

        # Convert set to sorted list for consistent ordering
        search_terms = sorted(list(all_last_names))

        logger.info(f"\nFirst 10 search terms: {search_terms[:10]}")
        logger.info(f"Last 10 search terms: {search_terms[-10:]}")

        return search_terms

    except ClientError as e:
        logger.error(f"Error reading from S3: {e}")
        raise


if __name__ == "__main__":
    # Test with actual S3 bucket
    bucket = 'cre-mortgages'
    prefixes = [
        'florida/broward/yearly/',  # Historical data (2017-2019)
        'florida/broward/daily/',   # Ongoing daily updates
    ]

    logger.info("Testing S3 reading function...")
    search_terms = read_search_terms_from_s3(bucket=bucket, prefixes=prefixes)

    logger.info(f"\n{'='*70}")
    logger.info("SAMPLE SEARCH TERMS")
    logger.info(f"{'='*70}")
    logger.info(f"\nTotal unique borrower last names: {len(search_terms)}")
    logger.info(f"\nRandom sample of 20 search terms:")
    import random
    sample = random.sample(search_terms, min(20, len(search_terms)))
    for i, term in enumerate(sample, 1):
        logger.info(f"  {i:2d}. {term}")

    logger.info("\n✓ S3 reading test complete!")
