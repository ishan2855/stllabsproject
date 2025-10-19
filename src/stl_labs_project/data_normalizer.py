import anthropic
from pydantic import ValidationError
from typing import List, Dict, Any, Optional
import json
import os
from server_logging import logging
from data_models import PhysicalHardwareModel, SaasOktaModel
from data_models import NormalizedSaasOktaModel, NormalizedPhysicalHardwareModel
from constants import MODEL_ID

logger = logging.getLogger(__file__)

# ============= Claude Normalizer =============

class ClaudeDataNormalizer:
    """
    Uses Claude to normalize messy data into Pydantic models
    with iterative refinement based on validation failures
    """

    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.client = anthropic.Anthropic(api_key=self.api_key)
        self.max_retries = 3

    def normalize_data(
            self,
            raw_model: PhysicalHardwareModel | SaasOktaModel,
            target_model: type[NormalizedSaasOktaModel | NormalizedPhysicalHardwareModel],
            fields_to_normalize: Optional[List[str]] = None,
            context: str = ""
    ) -> Dict[str, Any]:

        """
        Normalize Pydantic model data using Claude with feedback loop

        Args:
            raw_model: Single Pydantic model instance
            target_model: Target Pydantic model to normalize to
            fields_to_normalize: Optional list of specific fields to normalize.
                                If None, normalizes all fields
            context: Additional context about the data

        Returns:
            Dict with normalized data and metadata
        """

        # Convert Pydantic models to dicts
        raw_dicts = raw_model.model_dump()

        # Get model schema
        schema = target_model.model_json_schema()

        # If specific fields requested, filter schema
        if fields_to_normalize:
            filtered_schema = self._filter_schema(schema, fields_to_normalize)
        else:
            filtered_schema = schema
            fields_to_normalize = list(schema.get('properties', {}).keys())

        # Initial prompt
        prompt = self._build_prompt(
            raw_dicts,
            filtered_schema,
            target_model.__name__,
            context,
            fields_to_normalize
        )

        validation_feedback = []

        for attempt in range(self.max_retries):
            logger.info(f"\n🤖 Claude Attempt {attempt + 1}/{self.max_retries}")

            # Call Claude
            response = self._call_claude(prompt, validation_feedback)
            logger.info(f"Claude Response: {response}")

            # Try to parse and validate
            try:
                normalized_data = json.loads(response)

                # Validate each item
                validated_items = []
                errors = []

                for idx, (item, original) in enumerate(zip(normalized_data, raw_dicts)):
                    try:
                        # If partial normalization, merge with original data
                        if fields_to_normalize and len(fields_to_normalize) < len(schema.get('properties', {})):
                            merged_item = {**original, **item}
                        else:
                            merged_item = item

                        validated = target_model(**merged_item)
                        validated_items.append(validated.dict())
                    except ValidationError as e:
                        errors.append({
                            "index": idx,
                            "item": item,
                            "original": original,
                            "errors": e.errors()
                        })

                if errors:
                    # Feed errors back to Claude
                    logger.error(f"❌ Validation failed for {len(errors)} items. Refining...")
                    validation_feedback = errors
                    prompt = self._build_refinement_prompt(
                        raw_dicts,
                        filtered_schema,
                        errors,
                        fields_to_normalize
                    )
                    continue
                else:
                    result_data = validated_items
                    logger.info(f"✅ Success! Normalized {len(validated_items)} item(s)")
                    return {
                        "success": True,
                        "normalized_data": result_data,
                        "attempts": attempt + 1,
                        "model": target_model.__name__,
                        "fields_normalized": fields_to_normalize
                    }

            except json.JSONDecodeError as e:
                logger.error(f"❌ JSON parsing failed: {e}")
                validation_feedback.append({
                    "error": "JSON parsing failed",
                    "message": str(e)
                })
                prompt = "The previous response was not valid JSON. Please respond with ONLY a valid JSON array."
                continue

        # Max retries reached
        failed_response = {
            "success": False,
            "error": "Failed to normalize data after maximum retries",
            "attempts": self.max_retries,
            "last_feedback": validation_feedback
        }
        logger.error(
            "Normalization failed even after 3 attempts. HUman in the loop needed"
            "Response is {}".format(failed_response))
        return failed_response

    @staticmethod
    def _filter_schema(schema: Dict, fields: List[str]) -> Dict:
        """Filter schema to only include specified fields"""
        filtered = schema.copy()
        if 'properties' in filtered:
            filtered['properties'] = {
                k: v for k, v in schema['properties'].items()
                if k in fields
            }
        if 'required' in filtered:
            filtered['required'] = [
                f for f in schema['required']
                if f in fields
            ]
        return filtered

    @staticmethod
    def _build_prompt(
            raw_data: List[Dict[str, Any]],
            schema: Dict,
            model_name: str,
            context: str,
            fields_to_normalize: List[str] = None
    ) -> str:
        """Build initial prompt for Claude"""

        fields_instruction = ""
        if fields_to_normalize:
            fields_instruction = f"\nONLY NORMALIZE THESE FIELDS: {', '.join(fields_to_normalize)}\nLeave all other fields unchanged."
        prompt = f"""
        You are a data normalization expert. Your task is to transform messy, inconsistent data into a clean, standardized format.

        TARGET SCHEMA ({model_name}):
        {json.dumps(schema, indent=2)}
        {fields_instruction}
        
        RAW DATA TO NORMALIZE:
        {json.dumps(raw_data, indent=2)}
        
        {f"CONTEXT: {context}" if context else ""}
        
        INSTRUCTIONS:
        1. Transform each item in the raw data to match the target schema exactly
        2. {'ONLY normalize the specified fields: ' + ', '.join(fields_to_normalize) if fields_to_normalize else 'Normalize all fields'}
        3. Normalize field names (e.g., "e-mail" → "email", "usr_name" → "username")
        4. Convert data types appropriately (e.g., string numbers to integers)
        5. Handle missing fields by using null or reasonable defaults
        6. Clean up messy data (trim whitespace, fix formatting)
        7. Ensure all required fields are present
        8. Validate email formats, age ranges, etc.
        
        RESPOND WITH ONLY A JSON ARRAY - NO EXPLANATIONS OR MARKDOWN:
        """
        return prompt

    @staticmethod
    def _build_refinement_prompt(
            raw_data: List[Dict[str, Any]],
            schema: Dict,
            errors: List[Dict],
            fields_to_normalize: List[str] = None
    ) -> str:
        """Build refinement prompt based on validation errors"""

        fields_instruction = ""
        if fields_to_normalize:
            fields_instruction = f"\nREMEMBER: Only normalize these fields: {', '.join(fields_to_normalize)}"
        prompt = f"""
        The previous normalization attempt had validation errors. Please fix them.

        RAW DATA:
        {json.dumps(raw_data, indent=2)}
        
        TARGET SCHEMA:
        {json.dumps(schema, indent=2)}
        {fields_instruction}
        
        VALIDATION ERRORS FROM PREVIOUS ATTEMPT:
        {json.dumps(errors, indent=2)}
        
        Please analyze the errors and normalize the data correctly. Common issues:
        - Email format must be valid (contain @)
        - Age must be between 18 and 120
        - Numeric fields must be valid numbers
        - Required fields must not be null
        - String length constraints must be respected
        
        RESPOND WITH ONLY A CORRECTED JSON ARRAY:
        """
        return prompt

    def _call_claude(self, prompt: str, feedback: List = None) -> str:
        """Call Claude API"""

        messages = [{"role": "user", "content": prompt}]

        if feedback:
            messages.append({
                "role": "assistant",
                "content": "I'll fix those validation errors."
            })

        response = self.client.messages.create(
            model=MODEL_ID,
            max_tokens=4096,
            messages=messages
        )

        return response.content[0].text