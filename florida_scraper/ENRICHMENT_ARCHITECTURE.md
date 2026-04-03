# Enrichment Pipeline Architecture

## Overview

The enrichment pipeline is a modular system for enriching loan data with additional information from various sources. Each enrichment step is implemented as an independent module that can be easily added, removed, or reordered.

## Pipeline Flow

```
S3 Loan Data → Filter Module → UCC Module → [Future Modules] → Enriched Output
```

## Module Architecture

### Base Module Interface (`enrichment/base.py`)

All enrichment modules inherit from `EnrichmentModule` and implement:
- `process(record)`: Process a single record (return enriched record or None to filter)
- `get_stats()`: Return module statistics
- Optional `cleanup()`: Release resources

### Module 1: Loan Amount Filter (`enrichment/filters.py`)

**Purpose**: Filter out loans below a threshold amount

**Configuration**:
- `min_amount`: Minimum loan amount (default: $1,000,000)

**Behavior**:
- Records with `loan_amount >= min_amount` → Pass through
- Records with `loan_amount < min_amount` → Return None (filtered out)
- Records with no `loan_amount` → Return None (filtered out)

**Output**: Same record structure (no modifications), or None

### Module 2: UCC Cross-Reference (`enrichment/ucc_xref.py`)

**Purpose**: Search Florida UCC database for borrower filings

**Configuration**:
- `max_records_per_borrower`: Limit UCC records per borrower (None = all)
- `enable_ocr`: Download TIFFs and extract collateral (default: True)
- `download_dir`: Temp directory for TIFF files (default: /tmp)
- `headless`: Run browser headless (default: False)

**Behavior**:
1. Extracts borrower names from `borrowers` field
2. Splits on `", "` to handle multiple borrowers
3. For each borrower:
   - Searches Florida UCC site
   - Extracts all UCC filing details
   - Downloads TIFF documents
   - Runs OCR to extract collateral information
4. Adds `ucc_filings` field to record

**Output**: Record with new `ucc_filings` field (see structure below)

## Enriched Data Structure

### Original Loan Record
```json
{
  "doc_number": "114127982",
  "record_date": "2017-01-03",
  "record_time": "081827",
  "doc_type": "M",
  "loan_amount": 1500000.0,
  "borrowers": "YOUNG,SOPHIA V, YOUNG,MICHAEL J",
  "lenders": "BANK OF AMERICA",
  "parcel_id": null,
  "legal_description": null,
  "doc_stamps": 625.8,
  "intangible_tax": 357.5,
  "page_count": 3
}
```

### Enriched Record (After UCC Module)

```json
{
  "doc_number": "114127982",
  "record_date": "2017-01-03",
  "record_time": "081827",
  "doc_type": "M",
  "loan_amount": 1500000.0,
  "borrowers": "YOUNG,SOPHIA V, YOUNG,MICHAEL J",
  "lenders": "BANK OF AMERICA",
  "parcel_id": null,
  "legal_description": null,
  "doc_stamps": 625.8,
  "intangible_tax": 357.5,
  "page_count": 3,

  "ucc_filings": {
    "YOUNG,SOPHIA V": [
      {
        "Status": "Filed",
        "Date Filed": "04/15/2024",
        "Expires": "04/15/2029",
        "Filings Completed Through": "04/14/2024",
        "Summary For Filing": "ORIGINAL FINANCING STATEMENT",
        "secured_parties": [
          {
            "raw": "BANK XYZ\n123 MAIN ST\nMIAMI FL 33101"
          }
        ],
        "debtor_parties": [
          {
            "raw": "YOUNG SOPHIA V\n456 OAK AVE\nFORT LAUDERDALE FL 33301"
          }
        ],
        "document_number": "202401234567",
        "collateral": "2023 TESLA MODEL 3 VIN: 5YJ3E1EB...",
        "_tiff_downloaded": true,
        "_ocr_success": true
      }
    ],
    "YOUNG,MICHAEL J": [
      {
        "Status": "Filed",
        "Date Filed": "03/10/2023",
        "secured_parties": [...],
        "debtor_parties": [...],
        "document_number": "202301987654",
        "collateral": "Business equipment and inventory...",
        "_tiff_downloaded": true,
        "_ocr_success": true
      },
      {
        "Status": "Lapsed",
        "Date Filed": "01/05/2018",
        ...
      }
    ]
  }
}
```

### Handling Edge Cases

**Case 1: No UCC filings found**
```json
{
  "doc_number": "114127982",
  ...
  "ucc_filings": null
}
```

**Case 2: Single borrower with UCC filings**
```json
{
  "borrowers": "SMITH,JOHN A",
  "ucc_filings": {
    "SMITH,JOHN A": [
      { /* UCC record 1 */ },
      { /* UCC record 2 */ }
    ]
  }
}
```

**Case 3: Multiple borrowers, only one has UCC filings**
```json
{
  "borrowers": "JONES,MARY, BROWN,TOM",
  "ucc_filings": {
    "JONES,MARY": [
      { /* UCC record */ }
    ]
  }
}
```
Note: `BROWN,TOM` key is not present if no results found

**Case 4: OCR failure**
```json
{
  "ucc_filings": {
    "DOE,JANE": [
      {
        "Status": "Filed",
        "collateral": null,
        "_tiff_downloaded": true,
        "_ocr_success": false,
        "_ocr_error": "Tesseract OCR failed"
      }
    ]
  }
}
```

## Pipeline Orchestrator (`enrichment/pipeline.py`)

**Key Features**:
- Chains modules in sequence
- Handles filtering (None returns from modules)
- Tracks statistics across all modules
- Manages resource cleanup

**Usage**:
```python
from enrichment.pipeline import EnrichmentPipeline
from enrichment.filters import LoanAmountFilter
from enrichment.ucc_xref import UCCCrossReference

pipeline = EnrichmentPipeline(modules=[
    LoanAmountFilter(min_amount=1000000.0),
    UCCCrossReference(config={'max_records_per_borrower': 5})
])

enriched_records = pipeline.process_batch(loan_records)
stats = pipeline.get_stats()
pipeline.cleanup()
```

## Adding New Enrichment Modules

To add a new enrichment module:

1. Create a new file in `enrichment/` directory
2. Inherit from `EnrichmentModule`
3. Implement `process(record)` method
4. Optionally implement `get_stats()` and `cleanup()`
5. Add to pipeline in desired position

Example:
```python
from enrichment.base import EnrichmentModule

class PropertyValueEnrichment(EnrichmentModule):
    def process(self, record):
        # Look up property value from external API
        parcel_id = record.get('parcel_id')
        if parcel_id:
            property_value = self._lookup_value(parcel_id)
            record['property_value'] = property_value
        return record
```

## Statistics Tracking

Each module tracks:
- Records processed
- Records enriched
- Records filtered
- Module-specific metrics

Pipeline tracks:
- Total input records
- Total output records
- Total filtered records
- Per-module statistics

## Future Enhancements

Potential additional modules:
- Property value enrichment (tax assessor APIs)
- Ownership history
- Environmental risk assessment
- Market comparables
- Bankruptcy cross-reference
- Corporate entity lookup
