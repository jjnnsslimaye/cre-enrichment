"""Quick script to explore S3 bucket structure and download a sample file."""
import boto3
import json
from pathlib import Path

# Set up S3 client (uses default AWS credential chain)
s3 = boto3.client('s3')

bucket = 'cre-mortgages'

print("=" * 70)
print("EXPLORING S3 BUCKET STRUCTURE")
print("=" * 70)

# List yearly partition
print("\n1. YEARLY PARTITION (florida/broward/yearly/):")
print("-" * 70)
yearly_response = s3.list_objects_v2(
    Bucket=bucket,
    Prefix='florida/broward/yearly/',
    MaxKeys=20
)

if 'Contents' in yearly_response:
    for obj in yearly_response['Contents']:
        size_kb = obj['Size'] / 1024
        print(f"  {obj['Key']:<50} {size_kb:>10.2f} KB")
    print(f"\nTotal files in yearly: {yearly_response.get('KeyCount', 0)}")
else:
    print("  No files found")

# List daily partition
print("\n2. DAILY PARTITION (florida/broward/daily/):")
print("-" * 70)
daily_response = s3.list_objects_v2(
    Bucket=bucket,
    Prefix='florida/broward/daily/',
    MaxKeys=20
)

if 'Contents' in daily_response:
    for obj in daily_response['Contents']:
        size_kb = obj['Size'] / 1024
        print(f"  {obj['Key']:<50} {size_kb:>10.2f} KB")
    print(f"\nTotal files shown: {daily_response.get('KeyCount', 0)}")
    if daily_response.get('IsTruncated'):
        print("  (More files exist...)")
else:
    print("  No files found")

# Download a sample yearly file
print("\n" + "=" * 70)
print("DOWNLOADING SAMPLE YEARLY FILE")
print("=" * 70)

if 'Contents' in yearly_response and len(yearly_response['Contents']) > 0:
    # Get first JSON file
    sample_file = None
    for obj in yearly_response['Contents']:
        if obj['Key'].endswith('.json') and not obj['Key'].endswith('/'):
            sample_file = obj['Key']
            break

    if sample_file:
        print(f"\nDownloading: {sample_file}")

        local_path = Path('sample_yearly_data.json')
        s3.download_file(bucket, sample_file, str(local_path))

        # Read and display structure
        with open(local_path) as f:
            data = json.load(f)

        print(f"\n✓ Downloaded to: {local_path}")
        print(f"  File size: {local_path.stat().st_size / 1024:.2f} KB")

        # Analyze structure
        print("\n" + "=" * 70)
        print("DATA STRUCTURE ANALYSIS")
        print("=" * 70)

        if isinstance(data, list):
            print(f"\nData type: List")
            print(f"Number of records: {len(data)}")
            if len(data) > 0:
                print(f"\nFirst record structure:")
                print(json.dumps(data[0], indent=2)[:2000])
                print("\nAll keys in first record:")
                for key in data[0].keys():
                    value = data[0][key]
                    value_preview = str(value)[:50] if value else "None"
                    print(f"  - {key}: {value_preview}")
        elif isinstance(data, dict):
            print(f"\nData type: Dictionary")
            print(f"Top-level keys: {list(data.keys())}")
            print(f"\nFull structure preview:")
            print(json.dumps(data, indent=2)[:2000])

    else:
        print("\nNo JSON files found in yearly partition")
else:
    print("\nNo files found in yearly partition")

print("\n" + "=" * 70)
