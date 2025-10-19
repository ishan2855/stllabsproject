from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional

class ValidationResult:
    """Holds validation results"""

    def __init__(self, is_valid: bool, errors: List[str] = None, data: Dict[str, Any] = None):
        self.is_valid = is_valid
        self.errors = errors or []
        self.data = data

    def __str__(self):
        if self.is_valid:
            return f"Valid payload with {len(self.data)} fields"
        return f"Invalid: {', '.join(self.errors)}"


class DataSourceValidator(ABC):
    """Abstract base class for all data source validators"""

    @abstractmethod
    def validate(self, payload: Dict[str, Any]) -> ValidationResult:
        """Validate the payload and return results"""
        pass

    def _check_required_fields(self, payload: Dict[str, Any], required: List[str]) -> List[str]:
        """Helper to check required fields"""
        errors = []
        for field in required:
            if field not in payload:
                errors.append(f"Missing required field: {field}")
        return errors


class UserDataValidator(DataSourceValidator):
    """Validates user data payloads"""

    def validate(self, payload: Dict[str, Any]) -> ValidationResult:
        errors = []

        # Check required fields
        required = ['user_id', 'email', 'username']
        errors.extend(self._check_required_fields(payload, required))

        # Validate email format
        if 'email' in payload and '@' not in payload['email']:
            errors.append("Invalid email format")

        # Validate user_id type
        if 'user_id' in payload and not isinstance(payload['user_id'], (int, str)):
            errors.append("user_id must be int or string")

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            data=payload if len(errors) == 0 else None
        )

class ValidatorFactory:
    """Factory class to create appropriate validators"""

    _validators = {
        'user': UserDataValidator
    }

    @classmethod
    def register_validator(cls, source_type: str, validator_class: type):
        """Register a new validator for a data source type"""
        cls._validators[source_type] = validator_class

    @classmethod
    def create_validator(cls, source_type: str) -> Optional[DataSourceValidator]:
        """Create and return appropriate validator"""
        validator_class = cls._validators.get(source_type)
        if validator_class:
            return validator_class()
        return None

    @classmethod
    def get_supported_types(cls) -> List[str]:
        """Return list of supported data source types"""
        return list(cls._validators.keys())


def validate_payload(source_type: str, payload: Dict[str, Any]) -> ValidationResult:
    """
    Main function to validate JSON payload

    Args:
        source_type: Type of data source (user, order, product, etc.)
        payload: JSON payload as dictionary

    Returns:
        ValidationResult object with validation status and errors
    """
    validator = ValidatorFactory.create_validator(source_type)

    if not validator:
        return ValidationResult(
            is_valid=False,
            errors=[f"Unknown source type: {source_type}. Supported types: {ValidatorFactory.get_supported_types()}"]
        )

    return validator.validate(payload)


# Example usage
if __name__ == "__main__":
    # Example 1: Valid user payload
    user_payload = {
        "user_id": 123,
        "email": "user@example.com",
        "username": "johndoe"
    }
    result = validate_payload("user", user_payload)
    print(f"User validation: {result}")

    # Example 2: Invalid order payload (missing fields)
    order_payload = {
        "order_id": "ORD-001",
        "items": []
    }
    result = validate_payload("order", order_payload)
    print(f"Order validation: {result}")
    if not result.is_valid:
        for error in result.errors:
            print(f"  - {error}")

    # Example 3: Valid product payload
    product_payload = {
        "product_id": "PROD-123",
        "name": "Laptop",
        "price": 999.99,
        "stock": 50
    }
    result = validate_payload("product", product_payload)
    print(f"Product validation: {result}")


    # Example 4: Adding a custom validator
    class EventDataValidator(DataSourceValidator):
        def validate(self, payload: Dict[str, Any]) -> ValidationResult:
            errors = []
            required = ['event_id', 'event_type', 'timestamp']
            errors.extend(self._check_required_fields(payload, required))
            return ValidationResult(
                is_valid=len(errors) == 0,
                errors=errors,
                data=payload if len(errors) == 0 else None
            )


    # Register the new validator
    ValidatorFactory.register_validator('event', EventDataValidator)

    event_payload = {
        "event_id": "EVT-001",
        "event_type": "click",
        "timestamp": "2025-10-17T10:00:00Z"
    }
    result = validate_payload("event", event_payload)
    print(f"Event validation: {result}")

    print(f"\nSupported types: {ValidatorFactory.get_supported_types()}")