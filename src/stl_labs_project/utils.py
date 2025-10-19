from pydantic import ValidationError

from data_models import DataType, PhysicalHardwareModel, SaasOktaModel


def validate_data(data, model):
    try:
        if model == DataType.HARDWARE:
            validated = PhysicalHardwareModel(**data)
        elif model == DataType.OKTA:
            validated = SaasOktaModel(**data)
        else:
            raise ValueError(f"Unknown model_type: {model}")

        return {
            "success": True,
            "model": model,
            "data": validated.model_dump()
        }
    except ValidationError as e:
        raise e