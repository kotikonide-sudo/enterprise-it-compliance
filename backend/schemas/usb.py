from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator
from schemas.common import ORMModel


class USBEventOut(ORMModel):
    id: int
    endpoint_id: int
    computer_name: Optional[str] = None
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    device_type: str
    manufacturer: Optional[str] = None
    serial_number: Optional[str] = None
    vendor_id: Optional[str] = None
    product_id: Optional[str] = None
    action: str
    is_authorized: bool
    user_name: Optional[str] = None
    event_time: datetime


class USBAllowlistBase(BaseModel):
    device_id: Optional[str] = None
    vendor_id: Optional[str] = Field(None, max_length=10)
    product_id: Optional[str] = Field(None, max_length=10)
    serial_number: Optional[str] = None
    description: Optional[str] = None
    allowed_departments: List[int] = Field(default_factory=list)
    access_level: Literal['full', 'read_only', 'blocked'] = 'full'
    expires_at: Optional[datetime] = None
    is_active: bool = True

    @model_validator(mode="after")
    def identifier_required(self):
        if not (self.device_id or self.serial_number or (self.vendor_id and self.product_id)):
            raise ValueError("Provide device_id, serial_number, or vendor_id + product_id")
        return self


class USBAllowlistCreate(USBAllowlistBase):
    pass


class USBAllowlistOut(ORMModel):
    id: int
    device_id: Optional[str] = None
    vendor_id: Optional[str] = None
    product_id: Optional[str] = None
    serial_number: Optional[str] = None
    description: Optional[str] = None
    allowed_departments: List[int] = []
    access_level: str
    approved_by: Optional[int] = None
    expires_at: Optional[datetime] = None
    is_active: bool
    created_at: Optional[datetime] = None


class USBOverview(BaseModel):
    events_24h: int
    blocked_24h: int
    unauthorized_24h: int
    unique_devices_7d: int
    allowlisted_devices: int
    top_endpoints: List[dict]
    by_device_type: dict


class USBExceptionRequest(BaseModel):
    endpoint_id: int
    device_id: Optional[str] = None
    vendor_id: Optional[str] = None
    product_id: Optional[str] = None
    serial_number: Optional[str] = None
    reason: str = Field(..., min_length=5)
    access_level: Literal['full', 'read_only'] = 'read_only'
    expires_at: Optional[datetime] = None
