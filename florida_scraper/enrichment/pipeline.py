"""Enrichment pipeline orchestrator."""
from typing import List, Dict, Any
import logging
from .base import EnrichmentModule

logger = logging.getLogger(__name__)


class EnrichmentPipeline:
    """Orchestrates multiple enrichment modules in sequence.

    Each record flows through the pipeline modules in order.
    Modules can filter, enrich, or pass through records.
    """

    def __init__(self, modules: List[EnrichmentModule]):
        """Initialize the pipeline.

        Args:
            modules: List of enrichment modules to apply in order
        """
        self.modules = modules
        self.total_input = 0
        self.total_output = 0

        logger.info("="*70)
        logger.info("ENRICHMENT PIPELINE INITIALIZED")
        logger.info("="*70)
        logger.info(f"Modules ({len(modules)}):")
        for i, module in enumerate(modules, 1):
            logger.info(f"  {i}. {module.name}")

    def process_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Process a single record through the pipeline.

        Args:
            record: The record to process

        Returns:
            The enriched record, or None if filtered out
        """
        current_record = record

        for module in self.modules:
            if current_record is None:
                # Record was filtered out by a previous module
                return None

            current_record = module.process(current_record)

        return current_record

    def process_batch(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Process a batch of records through the pipeline.

        Args:
            records: List of records to process

        Returns:
            List of enriched records (filtered records excluded)
        """
        logger.info("\n" + "="*70)
        logger.info(f"PROCESSING BATCH: {len(records)} records")
        logger.info("="*70)

        self.total_input = len(records)
        enriched_records = []

        for i, record in enumerate(records, 1):
            logger.info(f"\n[{i}/{len(records)}] Processing doc_number: {record.get('doc_number')}")

            enriched = self.process_record(record)

            if enriched is not None:
                enriched_records.append(enriched)
                logger.info(f"  ✓ Record enriched and passed pipeline")
            else:
                logger.info(f"  ✗ Record filtered out")

        self.total_output = len(enriched_records)

        logger.info("\n" + "="*70)
        logger.info("BATCH PROCESSING COMPLETE")
        logger.info("="*70)
        logger.info(f"Input records: {self.total_input}")
        logger.info(f"Output records: {self.total_output}")
        logger.info(f"Filtered out: {self.total_input - self.total_output}")

        return enriched_records

    def get_stats(self) -> Dict[str, Any]:
        """Get statistics from all modules.

        Returns:
            Dict with pipeline and per-module statistics
        """
        stats = {
            'pipeline': {
                'total_input': self.total_input,
                'total_output': self.total_output,
                'total_filtered': self.total_input - self.total_output,
            },
            'modules': [module.get_stats() for module in self.modules]
        }
        return stats

    def cleanup(self):
        """Cleanup resources from all modules."""
        for module in self.modules:
            if hasattr(module, 'cleanup'):
                module.cleanup()
