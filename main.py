import bcrypt, shutil, os, time
from fastapi import Depends, FastAPI, Form, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from auth import create_access_token,get_current_user
from database import engine, get_db
from models import Base, Document, User
from schemas import RoleUpdate, SearchQuery, UserLogin,UserRegister
from utils import admin_required
from typing import Literal
from rag import process_and_index_document, collection, semantic_search

os.makedirs("uploads", exist_ok=True)

app = FastAPI()

Base.metadata.create_all(bind=engine)

@app.get("/protected")
def protected_route(current_user: User = Depends(get_current_user)):
    return {"message": f"Welcome {current_user.username}"}

#APIs to upload, manage, and retrieve financial documents

@app.post("/auth/register")
def register_user(user: UserRegister, db: Session = Depends(get_db)):
    # Implementation for user registration
    existing_user_mail = db.query(User).filter(User.email == user.email).first()
    if existing_user_mail:
        raise HTTPException(status_code=400,detail="Email already exists")
    else:
        hashed_password = bcrypt.hashpw(user.password.encode('utf-8'), bcrypt.gensalt())
        new_user = User(username=user.username, email=user.email, hashed_password=hashed_password)
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return {"message": f"{user.username} registered successfully"}

@app.post("/auth/login")
def login_user(user: UserLogin, db: Session = Depends(get_db)):
    # Implementation for user login
    
    existing_user = db.query(User).filter(User.email == user.email).first()
    if existing_user and bcrypt.checkpw(user.password.encode('utf-8'), existing_user.hashed_password):
        access_token = create_access_token(data={"sub": existing_user.email, "role": existing_user.role})
        return {"message": "User logged in successfully", "access_token": access_token, "token_type": "bearer"}
    else:
        raise HTTPException(status_code=401, detail="Invalid email or password")

@app.post("/documents/upload")
def upload_document(
    title: str = Form(...), 
    company_name: str = Form(...),
    document_type: Literal["invoice", "report", "contract"] = Form(...),
    file: UploadFile = File(...), 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
    ):
    if current_user.role in ["auditor", "client"]:
        raise HTTPException(status_code=403, detail="You do not have permission to upload documents")
    file_path = f"uploads/{current_user.id}_{int(time.time())}_{file.filename}"
    try:
        if file.content_type != "application/pdf":
            raise HTTPException(status_code=400, detail="Only PDF files are allowed")
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        new_document = Document(
            title=title,
            file_path=file_path,
            company_name=company_name,
            document_type=document_type,
            uploaded_by=current_user.id
            )
        db.add(new_document)
        db.commit()
        db.refresh(new_document)
        try:
            process_and_index_document(
                pdf_path=file_path, 
                document_id=new_document.id, 
                uploaded_by=current_user.id, 
                title=title, 
                document_type=document_type
                )
        except Exception as e:
            db.delete(new_document)
            db.commit()
            if os.path.exists(file_path):
                os.remove(file_path)
            raise HTTPException(status_code=500, detail=f"Document uploaded but failed to index: {str(e)}")
        return {
            "document_id": new_document.id,
            "title": new_document.title,
            "uploaded_by": new_document.uploaded_by,
            "message": "Document uploaded successfully"
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        db.rollback()
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"Failed to upload document: {str(e)}")

@app.get("/documents")
def list_all_documents(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role == "admin":
        db_documents = db.query(Document).all()
    else:
        db_documents = db.query(Document).filter(Document.uploaded_by == current_user.id).all()
    if not db_documents:
        return {"documents": [], "message": "No documents found"}
    else:
        return {"documents": [
            {
                "id": doc.id,
                "title": doc.title,
                "company_name": doc.company_name,
                "document_type": doc.document_type
            }
            for doc in db_documents
        ]}

@app.get("/documents/search")
def search_documents(
    query: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role == "admin":
        db_documents = db.query(Document).filter(
            Document.company_name.contains(query)
        ).all()

    else:
        db_documents = db.query(Document).filter(
            Document.company_name.contains(query),
            Document.uploaded_by == current_user.id
        ).all()

    return {"query": query, "results": [{"id": doc.id, "title": doc.title, "company_name": doc.company_name, "document_type": doc.document_type} for doc in db_documents]}

@app.get("/documents/{document_id}")
def get_document(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role == "admin":
        db_document = db.query(Document).filter(Document.id == document_id).first() # Admin can access any document by ID
    else:
        # Filter by both document ID AND owner ID (uploaded_by) to ensure users can only access their own documents
        db_document = db.query(Document).filter(
            Document.id == document_id,
            Document.uploaded_by == current_user.id
        ).first()
    
    if not db_document:
        # We use 404 even if doc exists but belongs to someone else to avoid information leakage
        raise HTTPException(status_code=404, detail="Document not found")
    else:
        return {"document": {
            "id": db_document.id,
            "title": db_document.title,
            "company_name": db_document.company_name,
            "document_type": db_document.document_type,
            "uploaded_by": db_document.uploaded_by,
            "created_at": db_document.created_at
            }
            }

@app.delete("/documents/{document_id}")
def delete_document(document_id: int,db: Session = Depends(get_db),current_user: User = Depends(get_current_user)):
    # Find document first
    del_document = db.query(Document).filter(Document.id == document_id).first()
    if not del_document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    # RBAC rules
    # Admin -> delete any document
    # Analyst -> delete only own documents
    # Auditor/Client -> cannot delete

    if current_user.role == "admin":
        pass
    elif current_user.role == "analyst":
        if del_document.uploaded_by != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You can only delete your own documents"
            )
    else:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to delete documents"
        )
    try:
        # Remove embeddings from ChromaDB
        collection.delete(
            where={"document_id": str(document_id)}
        )
        # Remove physical PDF file
        if os.path.exists(del_document.file_path):
            os.remove(del_document.file_path)

        # Remove DB record
        db.delete(del_document)
        db.commit()
        return {
            "message": f"Document with id {document_id} deleted successfully"
        }
    except Exception as e:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete document: {str(e)}"
        )

#APIs to implement Role-Based Access Control (RBAC)

@app.post("/roles/create")
def create_role(db: Session = Depends(get_db), current_user: User = Depends(admin_required)):
    return {"message": "Static role system in use", "available_roles": ["admin", "analyst", "auditor", "client" ]}

@app.post("/users/assign-role")
def assign_role(role_update: RoleUpdate, db: Session = Depends(get_db), current_user: User = Depends(admin_required)):
    target_user = db.query(User).filter(User.id == role_update.user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")
    target_user.role = role_update.role
    db.commit()
    return {"message": "Role assigned successfully"}

@app.get("/users/{user_id}/roles")
def get_user_roles(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(admin_required)):
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")
    else:
        return {"user_id": user_id, "roles": [target_user.role]}

@app.get("/users/{user_id}/permissions")
def get_user_permissions(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(admin_required)):
    permissions_map = {
        "admin": ["create", "read", "update", "delete"],
        "analyst": ["create", "read", "update"],
        "auditor": ["read"],  # Reviewing usually only requires reading
        "client": ["read"]
    }
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")
    else:
        user_permissions = permissions_map.get(target_user.role, [])
        return {"user_id": user_id, "permissions": user_permissions}

#APIs to implement RAG for financial document analysis

@app.post("/rag/index-document")
def index_document(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    db_document = db.query(Document).filter(Document.id == document_id, Document.uploaded_by == current_user.id).first()
    if not db_document:
        raise HTTPException(status_code=404, detail="Document not found")
    try:
        process_and_index_document(
            pdf_path=db_document.file_path,
            document_id=db_document.id,
            uploaded_by=current_user.id,
            title=db_document.title,
            document_type=db_document.document_type
        )
        return {"message": f"Document {document_id} indexed successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Indexing failed: {str(e)}")

@app.delete("/rag/remove-document/{document_id}")
def remove_document(document_id: int,db: Session = Depends(get_db),current_user: User = Depends(get_current_user)):
    # Find document
    db_document = db.query(Document).filter(Document.id == document_id).first()

    if not db_document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    # RBAC Rules
    # Admin -> can remove embeddings for any document
    # Analyst -> can remove embeddings only for own documents
    # Auditor/Client -> no permission

    if current_user.role == "admin":
        pass
    elif current_user.role == "analyst":
        if db_document.uploaded_by != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You can only remove embeddings for your own documents"
            )
    else:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to remove document embeddings"
        )
    try:
        # Remove vectors from ChromaDB
        collection.delete(
            where={"document_id": str(document_id)}
        )

        return {
            "message": f"Document with id {document_id} removed from vector index successfully"
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to remove document embeddings: {str(e)}"
        )
#APIs to search and retrieve relevant information from indexed documents using RAG

@app.post("/rag/search")
def search_rag(search: SearchQuery, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not search.query.strip():
        raise HTTPException(status_code=400, detail="Search query cannot be empty")
    elif not collection.count():
        return {"query": search.query, "results": [], "message": "No indexed documents available for search"}
    elif current_user.role == "admin":
        search_results = semantic_search(query=search.query, uploaded_by=None)  # Admin can search across all documents
    else:
        search_results = semantic_search(query=search.query, uploaded_by=current_user.id)  # Regular users can only search their own documents
    return {"query": search.query, "results": search_results}

@app.get("/rag/context/{document_id}")
def get_document_context(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role == "admin":
        db_document = db.query(Document).filter(Document.id == document_id).first() # Admin can access any document by ID
    else:
        db_document = db.query(Document).filter(
            Document.id == document_id,
            Document.uploaded_by == current_user.id
        ).first()
    if not db_document:
        raise HTTPException(status_code=404, detail="Document not found")
    document_context = collection.get(where={"document_id": str(document_id)})
    return {"document_id": document_id,"chunks": document_context.get("documents", []),"metadata": document_context.get("metadatas", [])}