class DatasetMetadataUnavailableError(RuntimeError):
    """Raised when a domain's metadata artifact cannot be read or validated."""

    def __init__(self, dataset_name: str) -> None:
        super().__init__(f"{dataset_name} dataset metadata is unavailable or invalid.")
