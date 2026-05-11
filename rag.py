import pdfplumber
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer
import chromadb

# Load embedding model once globally
embedding_model = SentenceTransformer("all-MiniLM-L6-v2")

# Persistent local ChromaDB
chroma_client = chromadb.PersistentClient(path="./chroma_db")

# Create or load collection
collection = chroma_client.get_or_create_collection(
    name="financial_documents"
)

def table_to_string(table):
    """Convert a pdfplumber table (list of rows) into clean text."""
    lines = []
    for row in table:
        # Replace None with empty string and join columns with ' | '
        clean_row = [col if col is not None else "" for col in row]
        line = " | ".join(clean_row)
        lines.append(line)
    return "\n".join(lines)

def clean_text(text):
    """Basic text cleaning: remove extra whitespace."""
    return " ".join(text.split())

def extract_text_from_pdf(pdf_path):
    """Extract text and tables from a single PDF file."""
    content = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""  # Sometimes None
                content.append(text)

                tables = page.extract_tables()

                if tables:
                    for table in tables:
                        table_text = table_to_string(table)
                        content.append(table_text)
        pdf_data = clean_text("\n".join(content))
        if not pdf_data.strip():
            raise Exception("No text extracted from PDF")
        return pdf_data
    except Exception as e:
        raise Exception(f"Error processing PDF: {str(e)}")

def chunk_text(text):
    """Split text into chunks of a specified maximum length."""
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=150)
    chunks = text_splitter.split_text(text)
    if not chunks:
        raise Exception("Text splitting resulted in no chunks")
    return chunks

def generate_embeddings_and_store(chunks, document_id, uploaded_by, title, document_type):
    collection.delete(where={"document_id": str(document_id)})
    embeddings = embedding_model.encode(chunks).tolist()
    emb_ids = []
    emb_metadatas = []
    for i, chunk in enumerate(chunks):
        emb_ids.append(f"{document_id}_{i}")
        metadata = {"chunk_index": i, "document_id": str(document_id), "uploaded_by": str(uploaded_by), "title": str(title), "document_type": str(document_type)}
        emb_metadatas.append(metadata)
        
    collection.add(ids=emb_ids, documents=chunks, embeddings=embeddings, metadatas=emb_metadatas)

def process_and_index_document(pdf_path, document_id, uploaded_by, title, document_type):
    """Main function to process a PDF and index its content."""
    try:
        text = extract_text_from_pdf(pdf_path)
        chunks = chunk_text(text)
        generate_embeddings_and_store(chunks=chunks, document_id=document_id, uploaded_by=uploaded_by, title=title, document_type=document_type)
    except Exception as e:
        raise RuntimeError(f"Failed to index document: {str(e)}")

def semantic_search(query, uploaded_by, top_k=5):
    """Perform a semantic search over the indexed documents."""
    query_embedding = embedding_model.encode([query])[0].tolist()
    if uploaded_by is None:
        results = collection.query(query_embeddings=[query_embedding], n_results=top_k)
    else:
        results = collection.query(query_embeddings=[query_embedding], where={"uploaded_by": str(uploaded_by)}, n_results=top_k)
    documents = results.get("documents") or [[]]
    metadatas = results.get("metadatas") or [[]]
    distances = results.get("distances") or [[]]
    combined_results = list(zip(documents[0], metadatas[0], distances[0]))
    reranked_results = sorted(combined_results, key=lambda x: x[2])[:top_k]
    if not reranked_results:
        return {"documents": [], "metadata": [], "distances": []}
    else:
        return {"results": [{"document": doc,
                             "metadata": metadata,
                             "distance": distance} for doc, metadata, distance in reranked_results
                             ]}
