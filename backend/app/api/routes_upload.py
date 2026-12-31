from fastapi import APIRouter, Depends, UploadFile, File
from sqlalchemy.orm import Session

from ..models.upload_models import PDFUploadResponse
from ..services.context_upload.document_service import store_document
from ..services.context_upload.pdf_service import extract_text_from_pdf
from ..core.exceptions import UploadInvalidTypeError, UploadFileTooLargeError
from ..core.auth_utils import get_current_user
from ..db import get_db
from ..models.sql_models import User

router = APIRouter(prefix="/upload", tags=["upload"])

MAX_PDF_SIZE_MB = 20
MAX_PDF_SIZE = MAX_PDF_SIZE_MB * 1024 * 1024
PDF_MAGIC_BYTES = b"%PDF"

@router.post("/pdf", response_model=PDFUploadResponse)
def upload_pdf(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if file.size is not None and file.size > MAX_PDF_SIZE:
        raise UploadFileTooLargeError(MAX_PDF_SIZE_MB)

    data = file.file.read()

    if not data.startswith(PDF_MAGIC_BYTES):
        raise UploadInvalidTypeError()

    filename = file.filename or "upload.pdf"
    text = extract_text_from_pdf(data, filename=filename)
    # Ein PDF ohne Text lehnt das Frontend ab, es wird nie verwendet.
    document_id = store_document(db, current_user.id, filename, data) if text else None

    return PDFUploadResponse(
        filename=filename,
        char_count=len(text),
        extracted_text=text,
        document_id=document_id,
    )
