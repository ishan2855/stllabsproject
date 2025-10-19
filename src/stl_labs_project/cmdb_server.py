from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request, status, Body
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from server_logging import logging
from data_models import DataType, PhysicalHardwareModel, SaasOktaModel
from typing import List, Dict, Any
from data_models import NormalizedPhysicalHardwareModel, NormalizedSaasOktaModel
from data_normalizer import ClaudeDataNormalizer
from db_thick_client import DBThickClient
from constants import MONGODB_URL, RAW_DB_COLLECTION, NORMALIZED_DB_COLLECTION
from mongodb_mcp_client import MongoDBMCPClient
from utils import validate_data

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await mongodb_mcp_client.connect()
    yield
    # Shutdown
    await mongodb_mcp_client.disconnect()
app = FastAPI(title="CI Management API", version="1.0.0", lifespan=lifespan)
db_client = DBThickClient()
mongodb_mcp_client = MongoDBMCPClient()
data_normalizer = ClaudeDataNormalizer()
logger = logging.getLogger(__file__)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Catch ALL unhandled exceptions and return 500
    This is the main solution - catches any error that bubbles up
    """
    logger.error(f"Unhandled exception: {exc}", exc_info=True)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": "Internal server error",
            "detail": str(exc) if app.debug else "An unexpected error occurred"
        }
    )


@app.exception_handler(PyMongoError)
async def mongodb_exception_handler(request: Request, exc: PyMongoError):
    """
    Specific handler for MongoDB errors
    """
    logger.error(f"MongoDB error: {exc}", exc_info=True)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": "Database error",
            "detail": "A database error occurred"
        }
    )


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    """
    Specific handler for ValueError (treat as 400 Bad Request)
    """
    logger.error(f"ValueError: {exc}")

    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={
            "success": False,
            "error": "Invalid input",
            "detail": str(exc)
        }
    )

@app.on_event("startup")
async def startup_event():
    """Log application startup"""
    logger.info("=" * 60)
    logger.info("FastAPI Application Starting")
    logger.info("=" * 60)


@app.on_event("shutdown")
async def shutdown_event():
    """Log application shutdown"""
    logger.info("=" * 60)
    logger.info("FastAPI Application Shutting Down")
    logger.info("=" * 60)

@app.on_event("startup")
async def startup_db_client():
    """Connect to MongoDB on startup"""
    logger.info(f"Connecting to MongoDB at {MONGODB_URL}")
    # await raw_logs_collection.create_index("email", unique=True)
    logger.info("MongoDB connected!")


@app.on_event("shutdown")
async def shutdown_db_client():
    """Close MongoDB connection on shutdown"""
    db_client.close()
    logger.info("MongoDB connection closed")

# API Endpoints
@app.get("/")
def root():
    return {
        "message": "CI Management API",
        "version": "1.0.0",
        "endpoints": {
            "ingest": "POST /ingest",
            "devices": "GET /devices",
            "users": "GET /users",
            "apps": "GET /apps",
            "ci_detail": "GET /ci/{ci_id}",
            "ask": "POST /ask"
        }
    }


@app.post("/ingest", status_code=status.HTTP_201_CREATED)
def ingest_data(data_type: DataType = Query(...), items: List[Dict[str, Any]] = None):
    """
    Single endpoint with Union of Pydantic models
    FastAPI will attempt to validate against all models in the Union.
    Usage:
    POST /ingest?data_type=hardware
    Body: [{"device_id":"C-19283","hostname":"laptop-jdoe","assigned_to":"John D.","os":"macos","ip_address":"10.10.22.5","last_checkin":"2024-06-12T14:30:00Z","location":"New York HQ","encryption_status":"FileVault Enabled","status":"active"}]

    POST /data?data_type=okta
    Body: [{"user_id":"u_110","name":"Jane Doe","email":"jane.d@example.com","groups":["Engineering","Admins"],"apps":["GitHub","Slack","Salesforce"],"mfa_enabled":"true","last_login":"2024-07-15T10:03:00Z","status":"ACTIVE"}]
    """

    if not items:
        raise HTTPException(
            status_code=400,
            detail={
                "success": False,
                "error": "Items list cannot be empty"
            }
        )
    normalized_data = []
    for item in items:
        try:
            validated = validate_data(item, data_type)
            db_client.insert_one_document(validated['data'], RAW_DB_COLLECTION)
        except Exception as e:
            logger.error("Error validating item: {}. Error thrown {}".format(item, e))
            logger.info("Continuing to Process remaining elements")

        if data_type == DataType.HARDWARE:
            logger.info("Received Hardware Data")
            logger.info("Raw Hardware Dat is {}".format(item))
            response = data_normalizer.normalize_data(PhysicalHardwareModel(**item), NormalizedPhysicalHardwareModel)
        else:
            logger.info("Received Okta Saas Data")
            logger.info("Raw Okta Saas Data is {}".format(item))
            response = data_normalizer.normalize_data(SaasOktaModel(**item), NormalizedSaasOktaModel)
        if response['success']:
            logger.info(
                "Normalized Data is {} and fields normalized "
                " are {}".format(response['normalized_data'], response['fields_normalized'])
            )
            normalized_data.append(response['normalized_data'][0])
            db_client.insert_one_document(response['normalized_data'][0], NORMALIZED_DB_COLLECTION)
        else:
            logger.error(
                "Normalization via Claude Failed {} {}".format(response['error'], response['last_feedback'])
            )
        return f"Successfully inserted raw data {items} with its normalized version {normalized_data}"


@app.get("/devices", status_code=status.HTTP_200_OK)
def list_devices():
    """List all devices"""
    return db_client.get_distinct_devices()

@app.get("/users", status_code=status.HTTP_200_OK)
def list_users():
    """List all users"""
    return db_client.get_distinct_users()

@app.get("/apps", status_code=status.HTTP_200_OK)
def list_apps():
    """List all applications"""
    return db_client.get_distinct_apps()

@app.get("/ci/{ci_id}", status_code=status.HTTP_200_OK)
def get_ci_details(ci_id: str):
    """Fetch CI details by ID"""
    return db_client.get_ci_details(ci_id)

@app.post("/ask", status_code=status.HTTP_200_OK)
async def ask_query(query: str=Body(...)):
    """Handle natural language queries"""
    return await mongodb_mcp_client.query(query)

# Run with: uvicorn main:app --reload
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")