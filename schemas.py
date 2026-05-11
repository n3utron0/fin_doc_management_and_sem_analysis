from pydantic import BaseModel, EmailStr
from typing import Literal

class UserRegister(BaseModel):
    username: str
    email: EmailStr
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class DocumentUpload(BaseModel):
    title: str
    company_name: str
    document_type: Literal["invoice", "report", "contract"]

class RoleUpdate(BaseModel):
    user_id: int
    role: Literal["admin", "analyst", "auditor", "client"]

class SearchQuery(BaseModel):
    query: str