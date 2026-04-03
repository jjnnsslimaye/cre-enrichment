"""Filtering modules for loan records."""
from typing import Dict, Any
import logging
from .base import EnrichmentModule

logger = logging.getLogger(__name__)


class LoanAmountFilter(EnrichmentModule):
    """Filter records by minimum loan amount.

    Records with loan_amount below the threshold are filtered out.
    """

    def __init__(self, min_amount: float = 1000000.0):
        """Initialize the loan amount filter.

        Args:
            min_amount: Minimum loan amount threshold (default: $1,000,000)
        """
        super().__init__(config={'min_amount': min_amount})
        self.min_amount = min_amount
        self.total_processed = 0
        self.total_passed = 0
        self.total_filtered = 0

        logger.info(f"LoanAmountFilter: min_amount = ${min_amount:,.0f}")

    def process(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Filter record by loan amount.

        Args:
            record: Loan record to filter

        Returns:
            The record if it passes the filter, None if filtered out
        """
        self.total_processed += 1

        loan_amount = record.get('loan_amount')

        # Handle None or missing loan_amount
        if loan_amount is None:
            self.total_filtered += 1
            logger.debug(f"Filtered record (no loan_amount): doc_number={record.get('doc_number')}")
            return None

        # Apply filter
        if loan_amount >= self.min_amount:
            self.total_passed += 1
            return record
        else:
            self.total_filtered += 1
            logger.debug(f"Filtered record (${loan_amount:,.0f} < ${self.min_amount:,.0f}): doc_number={record.get('doc_number')}")
            return None

    def get_stats(self) -> Dict[str, Any]:
        """Get filtering statistics.

        Returns:
            Dict with processing statistics
        """
        return {
            'module': self.name,
            'total_processed': self.total_processed,
            'total_passed': self.total_passed,
            'total_filtered': self.total_filtered,
            'pass_rate': f"{(self.total_passed / self.total_processed * 100):.1f}%" if self.total_processed > 0 else "N/A"
        }


class HasUCCFilter(EnrichmentModule):
    """Filter records to only include those with UCC filing hits.

    Records without UCC filings are filtered out.
    Records with UCC filings are passed through unchanged.
    """

    def __init__(self):
        """Initialize UCC filter."""
        super().__init__(config={})
        self.total_processed = 0
        self.total_passed = 0
        self.total_filtered = 0

        logger.info("HasUCCFilter: Only records with UCC filings will pass")

    def process(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Filter record by presence of UCC filings.

        Args:
            record: Record with optional 'ucc_filings' field

        Returns:
            The record if ucc_filings exists and is not empty, None if filtered out
        """
        self.total_processed += 1

        ucc_filings = record.get('ucc_filings')

        # Check if UCC filings exist and are not empty
        if ucc_filings is None:
            # No UCC data at all
            self.total_filtered += 1
            logger.debug(f"Filtered record (no UCC data): doc_number={record.get('doc_number')}")
            return None

        if isinstance(ucc_filings, dict):
            # Check if any borrower has UCC filings
            has_filings = any(
                filings is not None and len(filings) > 0
                for filings in ucc_filings.values()
            )
            if has_filings:
                self.total_passed += 1
                return record
            else:
                self.total_filtered += 1
                logger.debug(f"Filtered record (empty UCC data): doc_number={record.get('doc_number')}")
                return None
        else:
            # Unexpected format
            self.total_filtered += 1
            logger.warning(f"Filtered record (unexpected UCC format): doc_number={record.get('doc_number')}")
            return None

    def get_stats(self) -> Dict[str, Any]:
        """Get filtering statistics.

        Returns:
            Dict with processing statistics
        """
        return {
            'module': self.name,
            'total_processed': self.total_processed,
            'total_passed': self.total_passed,
            'total_filtered': self.total_filtered,
            'pass_rate': f"{(self.total_passed / self.total_processed * 100):.1f}%" if self.total_processed > 0 else "N/A"
        }
