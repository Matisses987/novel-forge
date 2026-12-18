"""Shared exception hierarchy for Novel Forge."""


class NovelForgeError(Exception):
    """Base error for user-facing failures."""


class BookNotFoundError(NovelForgeError):
    """Raised when book.yaml cannot be located."""


class BookExistsError(NovelForgeError):
    """Raised when attempting to initialize an existing book."""


class ProfileNotFoundError(NovelForgeError):
    """Raised when a requested genre profile does not exist."""


class EmbeddingError(NovelForgeError):
    """Raised when an embedding API call fails or is misconfigured."""


class IndexMismatchError(NovelForgeError):
    """Raised when stored embedding model/dimension differs from current config."""


class FinalizeError(NovelForgeError):
    """Raised when a finalization safety gate blocks writing."""


class ExportError(NovelForgeError):
    """Raised when exporting cannot proceed."""
