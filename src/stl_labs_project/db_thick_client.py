from typing import Dict, Any

from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, DuplicateKeyError, PyMongoError

from server_logging import logging
from constants import MONGODB_URL, DATABASE_NAME, DB_CONNECTION_TIMEOUT

logger = logging.getLogger(__file__)

class DBThickClient:
    def __init__(self):
        self.__db_client = DBThickClient.__connect_to_mongodb()
        self.__db = self.__db_client[DATABASE_NAME]
        self.__raw_collection = self.__db["logs"]
        self.__normalized_collection = self.__db["normalized_logs"]
        self.__create_indices()

    def __create_indices(self):
        logger.info("Creating indices on app, user_id, device_id & ci_id for fast querying")
        self.__normalized_collection.create_index("apps")
        self.__normalized_collection.create_index("ci_id")
        self.__raw_collection.create_index("user_id")
        self.__raw_collection.create_index("device_id")

    @staticmethod
    def __connect_to_mongodb():
        """
        Connect to MongoDB with error handling
        Returns:
            MongoClient instance or None
        """
        try:
            # Create client
            client = MongoClient(MONGODB_URL,serverSelectionTimeoutMS=DB_CONNECTION_TIMEOUT)
            # Test connection
            client.admin.command('ping')
            logger.info("✓ Successfully connected to MongoDB")
            return client

        except ConnectionFailure as e:
            logger.error(f"✗ Failed to connect to MongoDB: {e}")
            return None

        except Exception as e:
            logger.error(f"✗ Unexpected error connecting to MongoDB: {e}")
            return None

    def insert_one_document(
            self,
            document:Dict[str, Any],
            collection_string:str
    ):
        """
        Insert a single document with error handling

        Args:
            collection-string: MongoDB collection string
            document: Dictionary to insert

        Returns:
            Inserted document ID or None
        """
        if collection_string == "normalized_logs":
            collection = self.__normalized_collection
        elif collection_string == "logs":
            collection = self.__raw_collection

        try:
            result = collection.insert_one(document)
            logger.info(f"✓ Document inserted with ID: {result.inserted_id}")
            return result.inserted_id

        except DuplicateKeyError as e:
            logger.error(f"✗ Duplicate key error: {e}")
            return None

        except PyMongoError as e:
            logger.error(f"✗ Error inserting document: {e}")
            return None

        except Exception as e:
            logger.error(f"✗ Unexpected error: {e}")
            return None

    def get_distinct_users(self):
        try:
            return self.__raw_collection.distinct("user_id")
        except PyMongoError as e:
            logger.error("Error getting distinct users: {}".format(e))
            raise e

    def get_distinct_devices(self):
        try:
            return self.__raw_collection.distinct("device_id")
        except PyMongoError as e:
            logger.error("Error getting distinct devices: {}".format(e))
            raise e

    def get_distinct_apps(self):
        try:
            return self.__normalized_collection.distinct("apps")
        except PyMongoError as e:
            logger.error("Error getting distinct apps: {}".format(e))
            raise e

    def get_ci_details(self, ci_id: str):
        try:
            document = self.__normalized_collection.find({'ci_id': ci_id})
            if not document:
                logger.warning(f"No document found for ci_id: {ci_id}")
            processed_documents = []
            for doc in document:
                del doc['_id']
                processed_documents.append(doc)
            return processed_documents
        except PyMongoError as e:
            logger.error("Error getting distinct ci: {}s".format(e))
            raise e

    def close(self):
        self.__db_client.close()
