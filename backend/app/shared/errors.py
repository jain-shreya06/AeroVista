class DatasetMetadataUnavailableError(RuntimeError):
    """Raised when a domain's metadata artifact cannot be read or validated."""

    def __init__(self, dataset_name: str) -> None:
        super().__init__(f"{dataset_name} dataset metadata is unavailable or invalid.")


class IndiaFareDatasetUnavailableError(RuntimeError):
    """Raised when the processed India fare discovery dataset is unavailable."""

    def __init__(self) -> None:
        super().__init__("India fare discovery dataset is temporarily unavailable.")
