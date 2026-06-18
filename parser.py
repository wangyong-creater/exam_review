import fitz  # PyMuPDF
from docx import Document
from pptx import Presentation


def extract_text_from_pdf(filepath):
    """从PDF文件提取文本"""
    text = ""
    try:
        doc = fitz.open(filepath)
        for page in doc:
            text += page.get_text()
        doc.close()
    except Exception as e:
        raise Exception(f"PDF解析失败: {str(e)}")
    return text


def extract_text_from_docx(filepath):
    """从DOCX文件提取文本"""
    text = ""
    try:
        doc = Document(filepath)
        for para in doc.paragraphs:
            text += para.text + "\n"
        # 也提取表格中的文本
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    text += cell.text + "\n"
    except Exception as e:
        raise Exception(f"DOCX解析失败: {str(e)}")
    return text


def extract_text_from_pptx(filepath):
    """从PPTX文件提取文本"""
    text = ""
    try:
        prs = Presentation(filepath)
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text += paragraph.text + "\n"
                # 也提取表格中的文本
                if shape.has_table:
                    for row in shape.table.rows:
                        for cell in row.cells:
                            text += cell.text + "\n"
            text += "\n--- 幻灯片分隔 ---\n\n"
    except Exception as e:
        raise Exception(f"PPTX解析失败: {str(e)}")
    return text


def extract_text(filepath):
    """根据文件类型提取文本"""
    lower = filepath.lower()
    if lower.endswith(".pdf"):
        return extract_text_from_pdf(filepath)
    elif lower.endswith(".docx"):
        return extract_text_from_docx(filepath)
    elif lower.endswith(".pptx"):
        return extract_text_from_pptx(filepath)
    else:
        raise Exception("不支持的文件格式，仅支持 PDF、DOCX 和 PPTX")
