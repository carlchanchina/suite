"""Stirling-PDF 3.x HTTP contract. No Frappe state, public URLs or storage ownership."""

import json
import re
import time
from io import BytesIO
from urllib.parse import quote, urlsplit
from zipfile import BadZipFile, ZipFile

import pymupdf as fitz
import requests

OPERATIONS = {
    "compress": "/api/v1/misc/compress-pdf",
    "rotate": "/api/v1/general/rotate-pdf",
    "merge": "/api/v1/general/merge-pdfs",
    "split": "/api/v1/general/split-pages",
    "ocr": "/api/v1/misc/ocr-pdf",
    "word": "/api/v1/convert/pdf/word",
    "excel": "/api/v1/convert/pdf/xlsx",
    "watermark": "/api/v1/security/add-watermark",
}
MAX_FILES = 100


class EngineError(Exception):
    """Only fixed, non-sensitive messages cross the adapter boundary."""


def validate_url(url):
    p = urlsplit(url)
    if (
        p.scheme not in ("http", "https")
        or not p.hostname
        or p.username
        or p.password
        or p.query
        or p.fragment
        or "\\" in url
        or any(c.isspace() for c in url)
    ):
        raise EngineError("Invalid Stirling-PDF server URL")
    return url.rstrip("/")


def validate_pdf(data):
    if not data.startswith(b"%PDF-"):
        raise EngineError("Only valid PDF files can be processed")
    try:
        with fitz.open(stream=data, filetype="pdf") as doc:
            if not doc.is_pdf or doc.needs_pass or doc.page_count < 1:
                raise ValueError
    except Exception:
        raise EngineError("Only valid unencrypted PDF files can be processed") from None


def operation_request(operation, options):
    if operation not in OPERATIONS or not isinstance(options, dict):
        raise EngineError("Unsupported PDF operation")
    if operation == "compress":
        data = dict(
            optimizeLevel="2", expectedOutputSize="", linearize="false", normalize="false", grayscale="false"
        )
    elif operation == "rotate":
        angle = options.get("angle")
        if type(angle) is not int or angle not in (90, 180, 270):
            raise EngineError("Choose a rotation of 90, 180 or 270 degrees")
        data = {"angle": str(angle)}
    elif operation == "merge":
        data = dict(sortType="orderProvided", removeCertSign="false")
    elif operation == "split":
        pages = str(options.get("pages", "all")).strip()
        if pages != "all" and (len(pages) > 500 or not re.fullmatch(r"[0-9, -]+", pages)):
            raise EngineError("Invalid split page numbers")
        data = dict(pageNumbers=pages)
    elif operation == "ocr":
        languages = options.get("languages", ["eng"])
        if (
            not isinstance(languages, list)
            or not 1 <= len(languages) <= 5
            or any(not isinstance(v, str) or not re.fullmatch(r"[a-z_]{3,20}", v) for v in languages)
        ):
            raise EngineError("Invalid OCR languages")
        data = dict(languages=languages, ocrType="skip-text", ocrRenderType="sandwich", sidecar="false")
    elif operation == "word":
        data = dict(outputFormat="docx")
    elif operation == "excel":
        # Stirling extracts tables from the page geometry; no field is required.
        data = dict()
    else:
        text = options.get("text", "")
        if not isinstance(text, str) or not text.strip() or len(text) > 200:
            raise EngineError("Watermark text is required (maximum 200 characters)")
        data = dict(
            watermarkType="text",
            watermarkText=text.strip(),
            alphabet="chinese",
            fontSize="30",
            rotation="45",
            opacity="0.25",
            convertPDFToImage="false",
            widthSpacer="50",
            heightSpacer="50",
            customColor="#d3d3d3",
        )
    return OPERATIONS[operation], data


OOXML_MARKERS = {"word": "word/document.xml", "excel": "xl/workbook.xml"}


def unpack_outputs(operation, data, *, max_bytes):
    if not data:
        # Stirling answers 204 when a table-based conversion finds nothing to write.
        raise EngineError(
            "Stirling-PDF returned no file; this PDF may contain no table to extract"
            if operation == "excel"
            else "PDF processing output exceeds the size limit"
        )
    if len(data) > max_bytes:
        raise EngineError("PDF processing output exceeds the size limit")
    if operation in OOXML_MARKERS:
        try:
            with ZipFile(BytesIO(data)) as archive:
                if (
                    OOXML_MARKERS[operation] not in archive.namelist()
                    or sum(entry.file_size for entry in archive.infolist()) > max_bytes
                ):
                    raise BadZipFile
        except BadZipFile:
            raise EngineError(
                "Stirling-PDF did not return a Word document"
                if operation == "word"
                else "Stirling-PDF did not return an Excel workbook"
            ) from None
        return [data]
    if operation == "split" and data.startswith(b"PK"):
        try:
            with ZipFile(BytesIO(data)) as archive:
                entries = [e for e in archive.infolist() if not e.is_dir()]
                if not entries or len(entries) > MAX_FILES or sum(e.file_size for e in entries) > max_bytes:
                    raise EngineError("Split output exceeds the file or size limit")
                # Do not extract engine-supplied names or paths onto the filesystem.
                outputs = [archive.read(e) for e in entries]
        except (BadZipFile, RuntimeError):
            raise EngineError("Invalid split archive") from None
    else:
        outputs = [data]
    for output in outputs:
        validate_pdf(output)
    return outputs


class Client:
    def __init__(self, url, api_key, check_access, *, max_bytes=100 * 1024 * 1024, timeout=600, session=None):
        self.url = validate_url(url)
        self._key = api_key
        self.check_access = check_access
        self.max_bytes = max_bytes
        self.deadline = time.monotonic() + timeout
        self.session = session or requests.Session()
        self.session.trust_env = False

    def close(self):
        self.session.close()

    def _request(self, method, path, **kwargs):
        self.check_access()
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise EngineError("Stirling-PDF processing timed out")
        try:
            r = self.session.request(
                method,
                self.url + path,
                headers={"X-API-KEY": self._key} if self._key else {},
                timeout=(min(5, remaining), min(60, remaining)),
                allow_redirects=False,
                stream=True,
                **kwargs,
            )
            try:
                if r.status_code in (401, 403):
                    raise EngineError("Stirling-PDF authentication failed")
                if not 200 <= r.status_code < 300:
                    raise EngineError("Stirling-PDF could not process this request")
                result = bytearray()
                for chunk in r.iter_content(64 * 1024):
                    if time.monotonic() >= self.deadline:
                        raise EngineError("Stirling-PDF processing timed out")
                    result.extend(chunk)
                    if len(result) > self.max_bytes:
                        raise EngineError("PDF processing output exceeds the size limit")
                return bytes(result), r.headers.get("Content-Type", "")
            finally:
                r.close()
        except requests.Timeout:
            raise EngineError("Stirling-PDF processing timed out") from None
        except requests.RequestException:
            raise EngineError("Stirling-PDF is unavailable") from None

    @staticmethod
    def _json(data):
        try:
            value = json.loads(data)
            if not isinstance(value, dict):
                raise ValueError
            return value
        except (ValueError, TypeError):
            raise EngineError("Invalid Stirling-PDF job response") from None

    @staticmethod
    def _id(value):
        if (
            not isinstance(value, str)
            or not re.fullmatch(r"[A-Za-z0-9_.@:-]{1,200}", value)
            or value in (".", "..")
        ):
            raise EngineError("Invalid Stirling-PDF job response")
        return quote(value, safe="")

    def health(self):
        data, _ = self._request("GET", "/api/v1/info/status")
        info = self._json(data)
        if info.get("status") != "UP":
            raise EngineError("Stirling-PDF is unavailable")
        # /info/status is public even when login is enabled; verify a protected,
        # read-only capability endpoint before claiming authentication works.
        self._request("GET", "/api/v1/ui-data/ocr-pdf")
        return {"version": str(info.get("version", "unknown"))[:40], "status": "UP"}

    def process(self, operation, sources, options, *, force_async=False):
        path, fields = operation_request(operation, options)
        multipart = [("fileInput", (name, stream, "application/pdf")) for name, stream in sources]
        async_mode = (
            force_async or operation == "ocr" or sum(s.seek(0, 2) for _, s in sources) >= 8 * 1024 * 1024
        )
        for _, stream in sources:
            stream.seek(0)
        data, kind = self._request(
            "POST", path, data=fields, files=multipart, params={"async": "true" if async_mode else "false"}
        )
        if "json" not in kind:
            return unpack_outputs(operation, data, max_bytes=self.max_bytes)
        job = self._id(self._json(data).get("jobId"))
        while True:
            data, _ = self._request("GET", f"/api/v1/general/job/{job}")
            state = self._json(data)
            if state.get("error"):
                raise EngineError("Stirling-PDF processing failed")
            if state.get("complete") is True:
                break
            if time.monotonic() + 1 >= self.deadline:
                raise EngineError("Stirling-PDF processing timed out")
            time.sleep(1)
        data, _ = self._request("GET", f"/api/v1/general/job/{job}/result/files")
        files = self._json(data).get("files")
        if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
            raise EngineError("Invalid Stirling-PDF job response")
        outputs, total = [], 0
        for file in files:
            file_id = self._id(file.get("fileId"))
            data, _ = self._request("GET", f"/api/v1/general/files/{file_id}")
            parts = unpack_outputs(operation, data, max_bytes=self.max_bytes)
            total += sum(map(len, parts))
            if total > self.max_bytes or len(outputs) + len(parts) > MAX_FILES:
                raise EngineError("PDF processing output exceeds the size limit")
            outputs.extend(parts)
        return outputs
