class ServiceError(Exception):
    """A failure with a message that is safe to show to the user."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status
