"""
Save 2019 UCC enrichment results to S3.
"""

import json
import boto3
from datetime import datetime

# Load checkpoint data
with open('checkpoint_2019.json', 'r') as f:
    checkpoint_data = json.load(f)

enriched_loans = checkpoint_data.get('enriched_loans', [])

# Calculate statistics
loans_with_ucc = [l for l in enriched_loans if l.get('ucc_filings')]
total_ucc_filings = sum(
    len(filings)
    for loan in loans_with_ucc
    for filings in loan.get('ucc_filings', {}).values()
    if isinstance(filings, list)
)

# Create output structure
output_data = {
    'metadata': {
        'year': 2019,
        'county': 'broward',
        'state': 'florida',
        'enrichment_stage': 'ucc',
        'processed_date': datetime.now().isoformat(),
        'total_loans': len(enriched_loans),
        'loans_with_ucc': len(loans_with_ucc),
        'total_ucc_filings': total_ucc_filings,
        'ucc_hit_rate': f"{len(loans_with_ucc)/len(enriched_loans)*100:.1f}%"
    },
    'loans': enriched_loans
}

# Save locally first
output_filename = f"enriched_ucc_2019_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
with open(output_filename, 'w') as f:
    json.dump(output_data, f, indent=2)

print(f"✓ Saved locally: {output_filename}")
print(f"  - Total loans: {len(enriched_loans):,}")
print(f"  - Loans with UCC: {len(loans_with_ucc):,}")
print(f"  - Total UCC filings: {total_ucc_filings:,}")

# Upload to S3
s3 = boto3.client('s3')
bucket_name = 'cre-mortgages'
s3_key = 'florida/broward/yearly/2019/enriched_ucc.json'

print(f"\nUploading to S3...")
print(f"  Bucket: {bucket_name}")
print(f"  Key: {s3_key}")

s3.upload_file(output_filename, bucket_name, s3_key)

print(f"\n✓ Upload complete!")
print(f"  s3://{bucket_name}/{s3_key}")
