from enum import Enum

from pydantic import BaseModel, EmailStr
from typing import List


# ============= Pydantic Models =============

class PhysicalHardwareModel(BaseModel):
    """Pydantic model for physical hardware data validation"""
    device_id: str
    hostname: str
    assigned_to: str
    os: str
    ip_address: str
    last_checkin: str
    location: str
    encryption_status: str
    status: str

    class Config:
        json_schema_extra = {
            "example": {
                "device_id": "C-19283",
                 "hostname": "laptop-jdoe",
                 "assigned_to": "John D.",
                 "os": "macos",
                 "ip_address": "10.10.22.5",
                 "last_checkin": "2024-06-12T14:30:00Z",
                 "location": "New York HQ",
                 "encryption_status": "FileVault Enabled",
                 "status": "active"
            }
        }

class NormalizedPhysicalHardwareModel(BaseModel):
    """Normalized Pydantic model for physical hardware data"""
    ci_type: str
    ci_id: str
    hostname: str
    ip_address: str
    os: str
    assigned_user: str
    location: str
    encryption: bool
    status: str

    class Config:
        json_schema_extra = {
            "example": {
                "ci_type": "device",
                "ci_id": "C-19283",
                 "hostname": "laptop-jdoe",
                 "ip_address": "10.10.22.5",
                 "os": "macOS",
                 "assigned_user": "John Doe",
                 "location": "New York HQ",
                 "encryption": True,
                 "status": "active"
            }
        }

class SaasOktaModel(BaseModel):
    """Pydantic model for okta data validation"""
    user_id: str
    name: str
    email: EmailStr
    groups: list[str]
    apps: list[str]
    mfa_enabled: bool
    last_login: str
    status: str

    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "u_110",
                 "name": "Jane Doe",
                 "email": "jane.d@example.com",
                 "groups": ["Engineering", "Admins"],
                 "apps": ["GitHub", "Slack", "Salesforce"],
                 "mfa_enabled": "true",
                 "last_login": "2024-07-15T10:03:00Z",
                 "status": "ACTIVE"
            }
        }

class NormalizedSaasOktaModel(BaseModel):
    """Normalized Pydantic model for okta data validation"""
    ci_type: str
    ci_id: str
    name: str
    email: EmailStr
    apps: List[str]
    mfa_enabled: bool
    last_login: str
    status: str

    class Config:
        json_schema_extra = {
            "example": {
                 "ci_type": "user",
                 "ci_id": "u_110",
                 "name": "Jane Doe",
                 "email": "jane.d@example.com",
                 "apps": ["GitHub", "Slack", "Salesforce"],
                 "mfa_enabled": True,
                 "status": "active",
                 "last_login": "2024-07-15T10:03:00Z"
            }
        }

class DataType(str, Enum):
    HARDWARE = "hardware"
    OKTA = "okta"