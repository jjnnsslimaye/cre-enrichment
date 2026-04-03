# Florida UCC Scraper

Standalone production scraper for Florida UCC filings from https://floridaucc.com/search

## Features

- ✅ **S3-driven input**: Read search terms from S3 loan data (customizable)
- ✅ **Retry logic**: Automatic retries for transient errors
- ✅ **TIFF download & OCR**: Extract collateral section from document images
- ✅ **Detail view pagination**: Efficiently navigate through results
- ✅ **Production logging**: File + console logging for debugging
- ✅ **JSON output**: Results saved to timestamped JSON files
- ✅ **No database coupling**: Load results into any database separately

## Prerequisites

1. **Python 3.11+**
2. **Tesseract OCR** (for collateral extraction)
   ```bash
   # macOS
   brew install tesseract

   # Ubuntu/Debian
   sudo apt-get install tesseract-ocr

   # Windows
   # Download from: https://github.com/UB-Mannheim/tesseract/wiki
   ```

3. **Playwright browsers**
   ```bash
   playwright install chromium
   ```

## Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers
playwright install chromium
```

## Configuration

Edit `CONFIG` dict in `scrape_florida.py`:

```python
CONFIG = {
    'url': 'https://floridaucc.com/search',
    'max_records_per_term': None,  # None = get all records, or set a limit (e.g., 100)
    'download_dir': '/tmp',        # Where to temporarily store TIFF files
    'enable_ocr': True,            # Extract collateral via OCR
    'max_retries': 3,              # Retry attempts for transient errors
    'retry_delay': 5,              # Seconds between retries
}
```

## Usage

### With S3 Input (Production)

1. Implement the `read_search_terms_from_s3()` function to parse your loan data:

```python
def read_search_terms_from_s3(bucket: str, prefix: str) -> List[str]:
    s3 = boto3.client('s3')

    # Example for CSV files:
    response = s3.get_object(Bucket=bucket, Key=f'{prefix}/loan_data.csv')
    df = pd.read_csv(response['Body'])

    # Extract debtor names
    search_terms = df['debtor_name'].unique().tolist()
    return search_terms
```

2. Update `main()` to use S3:

```python
search_terms = read_search_terms_from_s3(
    bucket='your-bucket-name',
    prefix='loan-data/florida/'
)
```

3. Run:

```bash
python scrape_florida.py
```

### With Hardcoded Terms (Testing)

The current version uses hardcoded terms for testing:

```python
search_terms = ['Johnson']
```

Run:

```bash
python scrape_florida.py
```

## Output

Results are saved to timestamped JSON files:

```
florida_ucc_results_20260311_173045.json
```

### Output Structure

```json
{
  "run_metadata": {
    "run_timestamp": "2026-03-11T17:30:45.123456",
    "total_search_terms": 1,
    "total_records": 5,
    "terms_succeeded": 1,
    "terms_failed": 0
  },
  "config": { ... },
  "search_term_summaries": [
    {
      "search_term": "Johnson",
      "records_found": 5
    }
  ],
  "results": [
    {
      "Status": "Filed",
      "Date Filed": "04/15/2024",
      "Expires": "04/15/2029",
      "Filings Completed Through": "03/09/2026",
      "Summary For Filing": "202400998777",
      "secured_parties": [
        {
          "raw": "CAMPUS USA CREDIT UNION PO BOX 147029, GAINESVILLE, FL, 32614-7029"
        }
      ],
      "debtor_parties": [
        {
          "raw": "JOHNSON ADAM CHESLEY 204 NE 53RD ST, OCALA, FL, 34479"
        }
      ],
      "document_number": "202400998777",
      "collateral": "YEAR MAKE MODEL VIN or SERIAL NUMBER\n2015 sea Fox Boat Co 220 VIPER/CC ...",
      "_search_term": "Johnson",
      "_scraped_at": "2026-03-11T17:30:45.123456",
      "_tiff_downloaded": true,
      "_ocr_success": true
    }
  ]
}
```

## Database Integration

The scraper outputs JSON files. To load into a database:

1. **Design your schema** based on the output structure
2. **Create a separate loader script** that reads the JSON and inserts into your DB
3. This separation keeps the scraper flexible and database-agnostic

Example loader pseudocode:

```python
# load_to_db.py
import json

with open('florida_ucc_results_20260311_173045.json') as f:
    data = json.load(f)

for record in data['results']:
    # Insert into your custom schema
    insert_into_florida_ucc_table(record)
```

## Logging

Logs are written to:
- **Console**: Real-time progress
- **florida_scraper.log**: Full execution log

## Retry Logic

The scraper automatically retries transient errors (timeouts, network issues):
- Max 3 attempts per search term (configurable)
- 5-second delay between retries (configurable)
- Non-transient errors fail immediately

## Troubleshooting

### OCR not working
```bash
# Verify Tesseract is installed
tesseract --version

# If not found, install it (see Prerequisites)
```

### Browser not launching
```bash
# Reinstall Playwright browsers
playwright install chromium --force
```

### S3 errors
```bash
# Check AWS credentials
aws configure list

# Test S3 access
aws s3 ls s3://your-bucket-name/
```

## Porting to New Project

To copy this scraper to a new PyCharm project:

1. Copy the entire `florida_scraper/` folder
2. Create a new virtual environment
3. Install dependencies: `pip install -r requirements.txt`
4. Install browsers: `playwright install chromium`
5. Implement S3 reading function for your data format
6. Run and test

## License

Internal use only.
