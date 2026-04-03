"""Simple script to load one yearly and one daily mortgage file from S3 for review."""
import boto3
import json

# S3 configuration
BUCKET = 'cre-mortgages'
YEARLY_FILE = 'florida/broward/yearly/2017/mortgages.json'
DAILY_FILE = 'florida/broward/daily/2026/03/02/mortgages.json'

print("=" * 80)
print("LOADING S3 FILES FOR REVIEW")
print("=" * 80)

# Create S3 client (uses default AWS credential chain)
s3 = boto3.client('s3')

# Load yearly file
print(f"\n1. Loading yearly file: {YEARLY_FILE}")
print("-" * 80)
yearly_obj = s3.get_object(Bucket=BUCKET, Key=YEARLY_FILE)
yearly_data = json.loads(yearly_obj['Body'].read())

print(f"   Type: {type(yearly_data)}")
print(f"   Number of records: {len(yearly_data)}")
print(f"\n   First record:")
print(json.dumps(yearly_data[0], indent=4))

# Load daily file
print(f"\n2. Loading daily file: {DAILY_FILE}")
print("-" * 80)
daily_obj = s3.get_object(Bucket=BUCKET, Key=DAILY_FILE)
daily_data = json.loads(daily_obj['Body'].read())

print(f"   Type: {type(daily_data)}")
print(f"   Number of records: {len(daily_data)}")
print(f"\n   First record:")
print(json.dumps(daily_data[0], indent=4))

print("\n" + "=" * 80)
print("FILES LOADED SUCCESSFULLY")
print("=" * 80)
print(f"\nYearly data available in variable: yearly_data ({len(yearly_data)} records)")
print(f"Daily data available in variable: daily_data ({len(daily_data)} records)")
print("\nData structure:")
print(f"  - Both are lists of mortgage records")
print(f"  - Each record has these keys: {list(yearly_data[0].keys())}")
