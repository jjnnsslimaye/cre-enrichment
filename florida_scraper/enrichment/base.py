"""Base enrichment module interface."""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class EnrichmentModule(ABC):
    """Base class for all enrichment modules.

    Each module implements a single enrichment step that can be
    inserted into or removed from the enrichment pipeline.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize the enrichment module.

        Args:
            config: Optional configuration dict for the module
        """
        self.config = config or {}
        self.name = self.__class__.__name__
        logger.info(f"Initialized enrichment module: {self.name}")

    @abstractmethod
    def process(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Process a single loan record.

        Args:
            record: The loan record to enrich

        Returns:
            The enriched record (may be same object or new dict)
            Return None to filter out the record from the pipeline
        """
        pass

    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about this module's processing.

        Returns:
            Dict of statistics (processed count, enriched count, etc.)
        """
        return {}
