from pathlib import Path
from datetime import datetime
import csv, hashlib, hmac, io, os, secrets, time
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Query, HTTPException, Request, Depends
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, Text, Float, Boolean, select, or_, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from urllib.parse import quote
from urllib.request import Request as URLRequest, urlopen
from urllib.error import URLError, HTTPError
import json

ROOT = Path(__file__).resolve().parent.parent
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(ROOT / 'data' / 'medsetu.db').as_posix()}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

class Base(DeclarativeBase):
    pass

class LegacyMedicine(Base):
    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(primary_key=True)
    search_terms: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    composition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    strength: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    form: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    manufacturer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    brand_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    generic_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    generic_composition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    generic_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    verdict: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(Text)

class CatalogueMedicine(Base):
    __tablename__ = "catalogue_medicines"
    medicine_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    display_name: Mapped[str] = mapped_column(Text)
    generic_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    composition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    strength: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dosage_form: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    route: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    manufacturer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    demo_price_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    demo_match_group: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    data_status: Mapped[str] = mapped_column(String(40), default="DEMO_ONLY")

class Kendra(Base):
    __tablename__ = "kendras"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    address: Mapped[str] = mapped_column(Text)
    pincode: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class VerifiedMedicine(Base):
    __tablename__ = "verified_medicines"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_name: Mapped[str] = mapped_column(Text)
    composition: Mapped[str] = mapped_column(Text)
    strength: Mapped[str] = mapped_column(Text)
    dosage_form: Mapped[str] = mapped_column(Text)
    pack_size: Mapped[str] = mapped_column(Text)
    manufacturer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    mrp_inr: Mapped[float] = mapped_column(Float)
    source_name: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    source_checked_at: Mapped[str] = mapped_column(String(30))
    effective_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    source_record_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class PMBIProduct(Base):
    __tablename__ = "pmbi_products"
    drug_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    generic_name: Mapped[str] = mapped_column(Text)
    unit_size: Mapped[str] = mapped_column(String(100))
    mrp_inr: Mapped[float] = mapped_column(Float)
    group_name: Mapped[str] = mapped_column(Text)
    source_file: Mapped[str] = mapped_column(String(200), default="PMBI Product List")
    imported_at: Mapped[str] = mapped_column(String(40))

class ComparisonCandidate(Base):
    __tablename__ = "comparison_candidates"
    record_key: Mapped[str] = mapped_column(String(250), primary_key=True)
    generic_formulation: Mapped[str] = mapped_column(Text)
    pmbi_drug_code: Mapped[str] = mapped_column(String(40))
    pmbi_product_name: Mapped[str] = mapped_column(Text)
    dosage_form: Mapped[str] = mapped_column(Text)
    pmbi_pack_size: Mapped[str] = mapped_column(String(80))
    pmbi_mrp: Mapped[float] = mapped_column(Float)
    pmbi_per_unit_mrp: Mapped[float] = mapped_column(Float)
    brand_composition: Mapped[str] = mapped_column(Text)
    brand_product: Mapped[str] = mapped_column(Text)
    manufacturer: Mapped[str] = mapped_column(Text)
    brand_pack_size: Mapped[str] = mapped_column(String(80))
    brand_mrp: Mapped[float] = mapped_column(Float)
    brand_per_unit_mrp: Mapped[float] = mapped_column(Float)
    brand_mrp_date: Mapped[str] = mapped_column(String(40))
    brand_price_source: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    pmbi_research_mrp: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pmbi_research_date: Mapped[str] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(Text)
    clinical_note: Mapped[str] = mapped_column(Text)
    pmbi_file_supplied_date: Mapped[str] = mapped_column(Text)
    formulation_key: Mapped[str] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(Text)
    confidence_level: Mapped[str] = mapped_column(Text)

engine_kwargs = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    if DATABASE_URL.startswith("sqlite"):
        (ROOT / "data").mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        # Keep the bundled demonstration catalogue capped at 32 rows.
        # Remove only the eight retired bundled IDs; preserve other admin records.
        retired_ids = [f"MED{i:03d}" for i in range(33, 41)]
        retired_rows = db.scalars(
            select(CatalogueMedicine).where(
                CatalogueMedicine.medicine_id.in_(retired_ids),
                CatalogueMedicine.data_status == "DEMO_ONLY"
            )
        ).all()
        for row in retired_rows:
            db.delete(row)
        if db.scalar(select(func.count()).select_from(CatalogueMedicine)) == 0:
            csv_file = ROOT / "data" / "medsetu_demo_medicine_catalogue.csv"
            if csv_file.exists():
                with csv_file.open("r", encoding="utf-8-sig", newline="") as f:
                    for item in csv.DictReader(f):
                        db.add(CatalogueMedicine(
                            medicine_id=item["medicine_id"], display_name=item["display_name"],
                            generic_name=item.get("generic_name"), composition=item.get("composition"),
                            strength=item.get("strength"), dosage_form=item.get("dosage_form"),
                            route=item.get("route"), manufacturer=item.get("manufacturer"),
                            demo_price_inr=float(item["demo_price_inr"]) if item.get("demo_price_inr") else None,
                            demo_match_group=item.get("demo_match_group"), data_status=item.get("data_status") or "DEMO_ONLY"))
        if db.scalar(select(func.count()).select_from(LegacyMedicine)) == 0:
            db.add(LegacyMedicine(search_terms="dolo 650|paracetamol 650|crocin 650|paracetamol", name="Paracetamol 650 mg (illustrative entry)", composition="Paracetamol 650 mg", strength="650 mg", form="Tablet", manufacturer="Not verified", brand_price=30, generic_name="Paracetamol 650 mg (sample catalogue entry)", generic_composition="Paracetamol 650 mg", generic_price=10, verdict="ask_doctor", reason="Illustrative catalogue data only. Confirm the exact product, current price, suitability and availability with a pharmacist or doctor.", confidence=0.82, source="Local demonstration dataset — not live government data"))
            db.add(LegacyMedicine(search_terms="thyronorm|thyroxine", name="Thyroxine 100 mcg (illustrative entry)", composition="Thyroxine 100 mcg", strength="100 mcg", form="Tablet", manufacturer="Not verified", brand_price=160, generic_name="No alternative confirmed", generic_composition="", generic_price=None, verdict="ask_doctor", reason="Thyroid medicines may require consistency and monitoring. Ask your prescriber before any brand change.", confidence=0.70, source="Local demonstration dataset — not live government data"))
        # Load the 32 source-backed comparison candidates once. These are not
        # represented as independently verified live prices; provenance and review
        # status remain visible in every API response.
        candidate_csv = ROOT / "data" / "medsetu_pmbi_nppa_comparison_candidates.csv"
        if candidate_csv.exists():
            with candidate_csv.open("r", encoding="utf-8-sig", newline="") as f:
                for item in csv.DictReader(f):
                    code = (item.get("PMBI Drug Code") or "").strip()
                    form_key = (item.get("Distinct formulation key") or "").strip()
                    key = f"{code}:{form_key}"
                    if not code:
                        continue
                    def num(field):
                        value = (item.get(field) or "").strip()
                        try: return float(value) if value else None
                        except ValueError: return None
                    def source_date(field):
                        value = (item.get(field) or "").strip()
                        for fmt in ("%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%d-%m-%Y"):
                            try:
                                return datetime.strptime(value, fmt).date().isoformat()
                            except ValueError:
                                pass
                        return "Not independently dated"
                    values = dict(
                        generic_formulation=item.get("Generic formulation",""),
                        pmbi_drug_code=code,
                        pmbi_product_name=item.get("PMBI exact product name (uploaded CSV)",""),
                        dosage_form=item.get("Dosage form / release",""),
                        pmbi_pack_size=item.get("PMBI pack size",""),
                        pmbi_mrp=num("PMBI MRP from uploaded CSV (INR)") or 0,
                        pmbi_per_unit_mrp=num("PMBI per-unit MRP (INR)") or 0,
                        brand_composition=item.get("Brand composition (source-page formulation label)",""),
                        brand_product=item.get("Branded product",""),
                        manufacturer=item.get("Manufacturer",""),
                        brand_pack_size=item.get("Brand pack size (units)",""),
                        brand_mrp=num("Brand MRP (INR)") or 0,
                        brand_per_unit_mrp=num("Brand MRP per unit (INR)") or 0,
                        brand_mrp_date=source_date("Brand MRP date"),
                        brand_price_source=item.get("Brand price source",""),
                        source_url=item.get("Source URL",""),
                        pmbi_research_mrp=num("PMBI MRP shown by research source (INR)"),
                        pmbi_research_date=source_date("PMBI source date shown"),
                        verification_status=item.get("Match / verification status",""),
                        clinical_note=item.get("Clinical note",""),
                        pmbi_file_supplied_date=item.get("PMBI file supplied date",""),
                        formulation_key=form_key,
                        source_type=item.get("Source type",""),
                        confidence_level=item.get("Confidence level","")
                    )
                    existing = db.get(ComparisonCandidate, key)
                    if existing:
                        for field, value in values.items():
                            setattr(existing, field, value)
                    else:
                        db.add(ComparisonCandidate(record_key=key, **values))
        # No Kendra rows are preloaded. The supplied source PDF contained only
        # the heading "List of Kendra" and no names, addresses, PIN codes or phones.
        # Do not invent listings; add verified records through the admin dashboard.
        db.commit()

init_db()

APP_SECRET = os.getenv("APP_SECRET", "local-development-secret-change-before-deploy")
serializer = URLSafeTimedSerializer(APP_SECRET, salt="medsetu-admin-session")
app = FastAPI(title="MedSetu API", description="Educational prototype. MedSetu informs; it never prescribes.", version="1.0.0")
app.mount("/static", StaticFiles(directory=ROOT / "frontend" / "static"), name="static")

class CompareRequest(BaseModel):
    query: Optional[str] = None
    medicine_name: Optional[str] = None
    medicine: Optional[str] = None
class LoginRequest(BaseModel):
    username: str
    password: str
class MedicineInput(BaseModel):
    medicine_id: str = Field(min_length=1, max_length=100)
    display_name: str = Field(min_length=1, max_length=250)
    generic_name: Optional[str] = None
    composition: Optional[str] = None
    strength: Optional[str] = None
    dosage_form: Optional[str] = None
    route: Optional[str] = None
    manufacturer: Optional[str] = None
    demo_price_inr: Optional[float] = Field(default=None, ge=0)
    data_status: str = "DEMO_ONLY"
class VerifiedMedicineInput(BaseModel):
    product_name: str = Field(min_length=1, max_length=250)
    composition: str = Field(min_length=1, max_length=500)
    strength: str = Field(min_length=1, max_length=100)
    dosage_form: str = Field(min_length=1, max_length=100)
    pack_size: str = Field(min_length=1, max_length=100)
    manufacturer: Optional[str] = None
    mrp_inr: float = Field(gt=0)
    source_name: str = Field(min_length=1, max_length=150)
    source_url: str = Field(min_length=10, max_length=1000)
    source_checked_at: str = Field(min_length=8, max_length=30)
    effective_date: Optional[str] = None
    source_record_id: Optional[str] = None

class KendraInput(BaseModel):
    name: str = Field(min_length=1, max_length=250)
    address: str = Field(min_length=1, max_length=1000)
    pincode: Optional[str] = None
    phone: Optional[str] = None
    verified: bool = False

def admin_user(): return os.getenv("MEDSETU_ADMIN_USERNAME", "")
def admin_password(): return os.getenv("MEDSETU_ADMIN_PASSWORD", "")
def require_admin(request: Request):
    token = request.cookies.get("medsetu_admin")
    if not token:
        raise HTTPException(status_code=401, detail="Admin login required")
    try:
        payload = serializer.loads(token, max_age=8 * 60 * 60)
    except (BadSignature, SignatureExpired):
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
    if not admin_user() or payload.get("u") != admin_user():
        raise HTTPException(status_code=401, detail="Admin session is invalid")
    return payload["u"]

@app.get("/")
def frontend_home(): return FileResponse(ROOT / "frontend" / "index.html")
@app.get("/admin", response_class=HTMLResponse)
def admin_page(): return FileResponse(ROOT / "frontend" / "admin.html")
@app.get("/sw.js")
def service_worker(): return FileResponse(ROOT / "frontend" / "sw.js", media_type="application/javascript", headers={"Cache-Control":"no-cache"})
@app.get("/health")
@app.get("/api/health")
def health(): return {"status":"ok", "database":"connected", "database_type":"postgresql" if DATABASE_URL.startswith("postgresql") else "sqlite-local"}
@app.get("/api/info")
def api_info(): return {"name":"MedSetu API", "status":"running", "docs":"/docs", "notice":"Educational prototype. MedSetu informs; it never prescribes."}


def _mcp_payload(response_text):
    """Read either JSON or Server-Sent Events returned by a Streamable HTTP MCP server."""
    text_body = (response_text or "").strip()
    if not text_body:
        return {}
    try:
        return json.loads(text_body)
    except Exception:
        pass
    events = []
    for line in text_body.splitlines():
        if line.startswith("data:"):
            raw = line[5:].strip()
            if raw and raw != "[DONE]":
                try:
                    events.append(json.loads(raw))
                except Exception:
                    continue
    return events[-1] if events else {"text": text_body[:12000]}

def _mcp_exchange(method, params=None, session_id=None, notification=False):
    body = {"jsonrpc": "2.0", "method": method}
    if not notification:
        body["id"] = int(time.time() * 1000) % 2147483647
    if params is not None:
        body["params"] = params
    data = json.dumps(body).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "MedSetu/1.0 (educational medicine price comparison)",
        "MCP-Protocol-Version": "2025-03-26"
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    req = URLRequest("https://counterfoil.in/mcp", data=data, headers=headers, method="POST")
    with urlopen(req, timeout=18) as response:
        new_session = response.headers.get("Mcp-Session-Id") or session_id
        raw = response.read().decode("utf-8", "replace")
    return _mcp_payload(raw), new_session

def _mcp_tool_arguments(tool, query):
    schema = tool.get("inputSchema") or {}
    props = schema.get("properties") or {}
    required = schema.get("required") or []
    args = {}
    preferred = ("query", "search", "term", "brand", "molecule", "composition", "medicine", "name", "q")
    string_keys = [k for k, v in props.items() if v.get("type") == "string"]
    ordered = [k for k in preferred if k in string_keys]
    ordered += [k for k in string_keys if k not in ordered]
    for key in required:
        if key in props and props[key].get("type") == "string":
            args[key] = query
    if not args and ordered:
        args[ordered[0]] = query
    return args

def _mcp_result_text(result):
    if not isinstance(result, dict):
        return str(result)[:12000]
    structured = result.get("structuredContent")
    if structured is not None:
        return json.dumps(structured, ensure_ascii=False)[:12000]
    content = result.get("content")
    if isinstance(content, list):
        parts = [str(x.get("text", "")) for x in content if isinstance(x, dict) and x.get("text")]
        if parts:
            return "\n".join(parts)[:12000]
    return json.dumps(result, ensure_ascii=False)[:12000]

@app.get("/api/brand-search")
def brand_search(q: str = Query(..., min_length=2, max_length=120)):
    """
    Search Counterfoil's free MCP record of NPPA-filed Indian brand MRPs.
    This is an independent aggregation of NPPA filings, not a direct NPPA API.
    """
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Enter a medicine or brand name.")
    try:
        init_result, session_id = _mcp_exchange("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "MedSetu", "version": "1.0"}
        })
        _mcp_exchange("notifications/initialized", {}, session_id, notification=True)
        listed, session_id = _mcp_exchange("tools/list", {}, session_id)
        tools = (listed.get("result") or {}).get("tools") or []
        if not tools:
            raise RuntimeError("The medicine-price service returned no searchable tools.")
        by_name = {str(t.get("name", "")).lower(): t for t in tools}
        wanted = ["search_medicines", "get_brand", "compare_prices"]
        outputs = []
        for wanted_name in wanted:
            tool = by_name.get(wanted_name)
            if not tool:
                continue
            args = _mcp_tool_arguments(tool, query)
            try:
                called, session_id = _mcp_exchange("tools/call", {
                    "name": tool["name"], "arguments": args
                }, session_id)
                result = called.get("result") or called
                outputs.append({
                    "tool": tool["name"],
                    "label": {"search_medicines":"Brand and formulation matches",
                              "get_brand":"Brand price details",
                              "compare_prices":"Other brands by composition"}.get(wanted_name, tool["name"]),
                    "data": _mcp_result_text(result),
                    "isError": bool(result.get("isError")) if isinstance(result, dict) else False
                })
            except Exception as tool_error:
                outputs.append({"tool": tool.get("name"), "label": wanted_name,
                                "data": "This lookup was unavailable: " + str(tool_error)[:240],
                                "isError": True})
        if not outputs:
            raise RuntimeError("The price service does not expose the expected medicine search tools.")
        return {
            "query": query,
            "provider": "Counterfoil medicine price record",
            "underlying_source": "NPPA company-filed medicine price records",
            "filing_period": "October 2026",
            "record_read_date": "14 December 2026",
            "refresh_frequency": "Weekly (provider-stated)",
            "attribution": "Source: Counterfoil medicine price record, derived from NPPA Pharma Sahi Daam filings. Free-use terms require attribution.",
            "provider_url": "https://counterfoil.in/medicines/",
            "data_status": "THIRD_PARTY_NPPA_DERIVED_RECORD",
            "results": outputs,
            "notice": "Filed MRP is a maximum retail price, not a live pharmacy selling price or stock confirmation. Matching records do not establish clinical interchangeability."
        }
    except HTTPError as exc:
        raise HTTPException(status_code=502, detail="Free medicine-price source returned HTTP " + str(exc.code))
    except (URLError, TimeoutError) as exc:
        raise HTTPException(status_code=503, detail="Free medicine-price source is temporarily unavailable.")
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not retrieve the free medicine-price record: " + str(exc)[:220])


@app.post("/api/compare")
@app.post("/compare")
@app.post("/api/search")
@app.post("/search")
def compare(payload: CompareRequest, db: Session = Depends(get_db)):
    query=(payload.query or payload.medicine_name or payload.medicine or "").strip()
    if not query: return {"result":{"name":"", "verdict":"not_enough_data", "reason":"Enter a medicine name to search."}}
    q=query.lower()

    # Brand-first workflow: when the user types a branded product, resolve it to a
    # source-backed candidate and return the corresponding PMBI alternative first.
    brand_candidate = db.scalar(select(ComparisonCandidate).where(
        func.lower(ComparisonCandidate.brand_product).like(f"%{q}%")
    ).order_by(ComparisonCandidate.brand_product).limit(1))
    if brand_candidate:
        related = db.scalars(select(ComparisonCandidate).where(
            ComparisonCandidate.formulation_key == brand_candidate.formulation_key
        )).all() if brand_candidate.formulation_key else [brand_candidate]
        alternatives = []
        for item in related:
            if item.pmbi_per_unit_mrp is None or item.brand_per_unit_mrp is None:
                continue
            delta = round(item.brand_per_unit_mrp - item.pmbi_per_unit_mrp, 2)
            alternatives.append({
                "name": item.pmbi_product_name or item.generic_formulation,
                "type": "Jan Aushadhi (PMBI generic)",
                "manufacturer": "Pradhan Mantri Bhartiya Janaushadhi Pariyojana",
                "composition": item.generic_formulation,
                "strength": item.generic_formulation,
                "form": item.dosage_form,
                "pack_size": item.pmbi_pack_size,
                "price": item.pmbi_mrp,
                "per_unit_price": item.pmbi_per_unit_mrp,
                "brand_name": item.brand_product,
                "brand_manufacturer": item.manufacturer,
                "brand_pack_size": item.brand_pack_size,
                "brand_pack_mrp": item.brand_mrp,
                "brand_per_unit_mrp": item.brand_per_unit_mrp,
                "difference_per_unit": delta if delta > 0 else None,
                "data_status": "SOURCE_BACKED_CANDIDATE_REVIEW_REQUIRED",
                "source": item.brand_price_source or "Source recorded in MedSetu comparison dataset",
                "source_date": item.brand_mrp_date or "Not independently dated",
                "verification_status": item.verification_status or "Exact pack label and current MRP require review"
            })
        alternatives.sort(key=lambda x: (x["per_unit_price"] is None, x["per_unit_price"] or 0))
        delta = round(brand_candidate.brand_per_unit_mrp - brand_candidate.pmbi_per_unit_mrp, 2)
        return {"result": {
            "name": brand_candidate.brand_product,
            "composition": brand_candidate.generic_formulation,
            "strength": brand_candidate.generic_formulation,
            "form": brand_candidate.dosage_form,
            "manufacturer": brand_candidate.manufacturer,
            "brand_price": brand_candidate.brand_per_unit_mrp,
            "brand_pack_mrp": brand_candidate.brand_mrp,
            "brand_pack_size": brand_candidate.brand_pack_size,
            "generic_name": brand_candidate.pmbi_product_name or brand_candidate.generic_formulation,
            "generic_composition": brand_candidate.generic_formulation,
            "generic_price": brand_candidate.pmbi_per_unit_mrp,
            "pmbi_pack_mrp": brand_candidate.pmbi_mrp,
            "pmbi_pack_size": brand_candidate.pmbi_pack_size,
            "pmbi_drug_code": brand_candidate.pmbi_drug_code,
            "saving": delta if delta > 0 else None,
            "alternatives": alternatives,
            "data_status": "SOURCE_BACKED_CANDIDATE",
            "verdict": "not_enough_data",
            "reason": "You searched for a branded medicine. MedSetu found a PMBI catalogue comparison candidate. Check exact active ingredients, strength, dosage form, release type and pack label. This is a price lead, not a verified therapeutic substitute.",
            "confidence": None,
            "source": "MedSetu PMBI/brand comparison candidate dataset",
            "source_url": "",
            "pack_size": "PMBI " + brand_candidate.pmbi_pack_size + " · Brand " + brand_candidate.brand_pack_size,
            "brand_mrp_date": brand_candidate.brand_mrp_date or "Not independently dated",
            "pmbi_research_date": "Not independently dated",
            "verification_status": brand_candidate.verification_status or "Manual pack verification required",
            "clinical_note": brand_candidate.clinical_note or "Do not switch medicines without a pharmacist or prescriber.",
            "brand_price_source": brand_candidate.brand_price_source or "Source details recorded in dataset",
            "price_basis": "MRP per unit; total pack MRPs and pack sizes displayed separately",
            "source_type": brand_candidate.source_type,
            "confidence_level": brand_candidate.confidence_level
        }}
    verified_match = db.scalar(select(VerifiedMedicine).where(or_(func.lower(VerifiedMedicine.product_name).like(f"%{q}%"),func.lower(VerifiedMedicine.composition).like(f"%{q}%"))).order_by(VerifiedMedicine.source_checked_at.desc()).limit(1))
    if verified_match:
        verified_alternatives = db.scalars(select(VerifiedMedicine).where(VerifiedMedicine.composition == verified_match.composition, VerifiedMedicine.strength == verified_match.strength, VerifiedMedicine.dosage_form == verified_match.dosage_form, VerifiedMedicine.pack_size == verified_match.pack_size, VerifiedMedicine.id != verified_match.id).order_by(VerifiedMedicine.mrp_inr.asc())).all()
        alternatives = [{"name":x.product_name,"manufacturer":x.manufacturer,"price":x.mrp_inr,"composition":x.composition,"strength":x.strength,"form":x.dosage_form,"pack_size":x.pack_size,"data_status":"VERIFIED_SOURCE","source":x.source_name,"source_checked_at":x.source_checked_at,"source_url":x.source_url} for x in verified_alternatives]
        return {"result": {"name": verified_match.product_name, "composition": verified_match.composition, "strength": verified_match.strength, "form": verified_match.dosage_form, "manufacturer": verified_match.manufacturer or "Not listed by source", "brand_price": verified_match.mrp_inr, "generic_name": "No verified comparison record", "generic_composition": "", "generic_price": None, "alternatives": alternatives, "verdict": "not_enough_data", "reason": "This is a source-documented listed MRP. It does not confirm local stock, the price at a specific shop, or clinical interchangeability. Check the exact pack and consult a registered pharmacist or prescriber before any change.", "confidence": None, "source": verified_match.source_name + " · checked " + verified_match.source_checked_at, "source_url": verified_match.source_url, "pack_size": verified_match.pack_size, "effective_date": verified_match.effective_date, "data_status": "VERIFIED_SOURCE"}}
    candidate = db.scalar(select(ComparisonCandidate).where(or_(
        func.lower(ComparisonCandidate.generic_formulation).like(f"%{q}%"),
        func.lower(ComparisonCandidate.pmbi_product_name).like(f"%{q}%"),
        func.lower(ComparisonCandidate.brand_product).like(f"%{q}%"),
        func.lower(ComparisonCandidate.brand_composition).like(f"%{q}%")
    )).limit(1))
    if candidate:
        per_unit_difference = round(candidate.brand_per_unit_mrp - candidate.pmbi_per_unit_mrp, 2)
        return {"result": {
            "name": candidate.brand_product,
            "composition": candidate.generic_formulation,
            "strength": candidate.generic_formulation,
            "form": candidate.dosage_form,
            "manufacturer": candidate.manufacturer,
            "brand_price": candidate.brand_per_unit_mrp,
            "generic_name": candidate.pmbi_product_name,
            "generic_composition": candidate.generic_formulation,
            "generic_price": candidate.pmbi_per_unit_mrp,
            "saving": per_unit_difference if per_unit_difference > 0 else None,
            "verdict": "not_enough_data",
            "reason": "Price comparison candidate only. The uploaded project dataset records source-backed values, but exact current pack labels and PMBI/brand pack equivalence have not been independently verified. Per-unit MRP comparison is arithmetic, not evidence of clinical interchangeability. Confirm with a pharmacist.",
            "confidence": None,
            "source": "MedSetu comparison dataset · supplied 11 Dec 2026 · review required",
            "source_url": candidate.source_url,
            "pack_size": "PMBI " + candidate.pmbi_pack_size + " · Brand " + candidate.brand_pack_size,
            "data_status": "SOURCE_BACKED_CANDIDATE",
            "pmbi_drug_code": candidate.pmbi_drug_code,
            "pmbi_pack_mrp": candidate.pmbi_mrp,
            "pmbi_per_unit_mrp": candidate.pmbi_per_unit_mrp,
            "brand_pack_mrp": candidate.brand_mrp,
            "brand_per_unit_mrp": candidate.brand_per_unit_mrp,
            "brand_mrp_date": candidate.brand_mrp_date,
            "pmbi_research_mrp": candidate.pmbi_research_mrp,
            "pmbi_research_date": candidate.pmbi_research_date or "Not independently dated",
            "verification_status": candidate.verification_status,
            "clinical_note": candidate.clinical_note,
            "brand_price_source": candidate.brand_price_source,
            "price_basis": "MRP per unit; pack MRPs and pack sizes shown separately",
            "source_type": candidate.source_type,
            "confidence_level": candidate.confidence_level
        }}
    # Search imported PMBI products; only reviewer-entered NPPA records can become brand candidates.
    import re
    pmbi_match = db.scalar(select(PMBIProduct).where(
        or_(func.lower(PMBIProduct.generic_name).like(f"%{q}%"),
            func.lower(PMBIProduct.drug_code)==q)
    ).order_by(PMBIProduct.generic_name).limit(1))
    if pmbi_match:
        def norm_tokens(value):
            words=set(re.findall(r"[a-z0-9]+", (value or "").lower()))
            return words-{"tablet","tablets","capsule","capsules","ip","usp","bp","oral","injection","injections","syrup","for","use"}
        p_tokens=norm_tokens(pmbi_match.generic_name)
        p_strength=set(re.findall(r"\d+(?:\.\d+)?\s?(?:mg|mcg|g|ml|iu|%)",pmbi_match.generic_name.lower()))
        p_form=next((x for x in ["tablet","capsule","injection","syrup","suspension","cream","ointment","gel","drops"] if x in pmbi_match.generic_name.lower()),"")
        def pack_measure(value):
            text=(value or "").lower().replace("’","'")
            match=re.search(r"(\d+(?:\.\d+)?)\s*(?:'s|tablets?|tabs?|capsules?|caps?)",text)
            if match: return float(match.group(1)),"count"
            match=re.search(r"(\d+(?:\.\d+)?)\s*(ml|millilitres?|milliliters?)",text)
            if match: return float(match.group(1)),"ml"
            match=re.search(r"(\d+(?:\.\d+)?)\s*(g|gm|grams?)",text)
            if match: return float(match.group(1)),"g"
            return None,None
        p_units,p_basis=pack_measure(pmbi_match.unit_size)
        brand_matches=[]
        for brand in db.scalars(select(VerifiedMedicine)).all():
            b_tokens=norm_tokens(brand.composition+" "+brand.strength)
            b_strength=set(re.findall(r"\d+(?:\.\d+)?\s?(?:mg|mcg|g|ml|iu|%)",(brand.composition+" "+brand.strength).lower()))
            b_form=(brand.dosage_form or "").lower()
            score=len(p_tokens & b_tokens)/max(1,len(p_tokens | b_tokens))
            form_ok=(not p_form or p_form in b_form or (p_form=="tablet" and "tab" in b_form) or (p_form=="capsule" and "cap" in b_form))
            if score>=0.70 and p_strength and p_strength==b_strength and form_ok:
                b_units,b_basis=pack_measure(brand.pack_size)
                same_basis=p_units is not None and b_units is not None and p_basis==b_basis
                p_per_unit=round(pmbi_match.mrp_inr/p_units,4) if p_units else None
                b_per_unit=round(brand.mrp_inr/b_units,4) if same_basis else None
                saving=round(b_per_unit-p_per_unit,4) if same_basis else None
                brand_matches.append({"name":brand.product_name,"manufacturer":brand.manufacturer,"price":brand.mrp_inr,
                    "pack_mrp":brand.mrp_inr,"per_unit_price":b_per_unit,"pmbi_per_unit_price":p_per_unit if same_basis else None,
                    "saving_per_unit":saving,"composition":brand.composition,"strength":brand.strength,"form":brand.dosage_form,
                    "pack_size":brand.pack_size,"source":brand.source_name,"source_url":brand.source_url,
                    "source_checked_at":brand.source_checked_at,"data_status":"NPPA_SOURCE_REVIEW_REQUIRED"})
        return {"result":{
            "name":pmbi_match.generic_name,"composition":pmbi_match.generic_name,"strength":"See full generic formulation",
            "form":p_form or "See product name","manufacturer":"Pradhan Mantri Bhartiya Janaushadhi Pariyojana",
            "brand_price":None,"generic_name":"Jan Aushadhi · Drug Code "+pmbi_match.drug_code,
            "generic_composition":pmbi_match.generic_name,"generic_price":pmbi_match.mrp_inr,
            "alternatives":brand_matches,"saving":None,"verdict":"not_enough_data",
            "reason":"PMBI catalogue record found. Brand matches are shown only when a source-documented NPPA record meets strict text, strength and dosage-form checks. Review the exact label and pack before comparing; price data does not establish clinical interchangeability.",
            "confidence":None,"source":"PMBI product list · "+pmbi_match.source_file+" · imported "+pmbi_match.imported_at,
            "source_url":"https://janaushadhi.gov.in/product-portfolio/product-view-list",
            "pack_size":pmbi_match.unit_size,"data_status":"PMBI_CATALOGUE",
            "pmbi_drug_code":pmbi_match.drug_code,"pmbi_pack_mrp":pmbi_match.mrp_inr,
            "nppa_url":"https://nppaipdms.gov.in/NPPA/PharmaSahiDaam/searchMedicine",
            "brand_match_count":len(brand_matches)
        }}
    legacy=db.scalars(select(LegacyMedicine)).all()
    match=next((r for r in legacy if any(t.strip().lower() in q or q in t.strip().lower() for t in r.search_terms.split("|"))),None)
    if match:
        d={k:getattr(match,k) for k in ["name","composition","strength","form","manufacturer","brand_price","generic_name","generic_composition","generic_price","verdict","reason","confidence","source"]}
        d["saving"]=round(d["brand_price"]-d["generic_price"],2) if d["brand_price"] is not None and d["generic_price"] is not None else None
        return {"result":d}
    c=db.scalar(select(CatalogueMedicine).where(or_(func.lower(CatalogueMedicine.display_name).like(f"%{q}%"),func.lower(CatalogueMedicine.generic_name).like(f"%{q}%"),func.lower(CatalogueMedicine.composition).like(f"%{q}%"),func.lower(CatalogueMedicine.medicine_id)==q)).limit(1))
    if c:
        siblings = db.scalars(
            select(CatalogueMedicine).where(
                CatalogueMedicine.demo_match_group == c.demo_match_group,
                CatalogueMedicine.medicine_id != c.medicine_id
            ).order_by(CatalogueMedicine.demo_price_inr.asc())
        ).all() if c.demo_match_group else []
        alternatives = [{
            "name": row.display_name,
            "manufacturer": row.manufacturer,
            "price": row.demo_price_inr,
            "composition": row.composition,
            "strength": row.strength,
            "form": row.dosage_form,
            "data_status": row.data_status
        } for row in siblings]
        cheapest = alternatives[0] if alternatives else None
        return {"result":{
            "name":c.display_name,"composition":c.composition,"strength":c.strength,
            "form":c.dosage_form,"manufacturer":c.manufacturer,"brand_price":c.demo_price_inr,
            "generic_name":"No verified alternative",
            "generic_composition":"",
            "generic_price":None,
            "alternatives":alternatives,
            "verdict":"not_enough_data",
            "reason":"These are illustrative catalogue entries grouped by matching demo composition, strength and dosage form. Brand names, manufacturers and prices are fictional test data, not verified market listings or proof of interchangeability. Confirm the exact product with a registered pharmacist or doctor before any change.",
            "confidence":None,
            "source":"MedSetu bundled demo catalogue — fictional test data, not live market data",
            "data_status":c.data_status,"route":c.route
        }}
    return {"result":{"name":query,"composition":"Not available in the local prototype dataset","brand_price":None,"generic_name":"No verified equivalent found","generic_price":None,"verdict":"not_enough_data","reason":"No reliable match exists in this prototype dataset. Do not infer equivalence from a similar name. Ask a pharmacist or doctor.","confidence":0,"source":"No matching local record"}}

@app.get("/api/medicines")
def list_catalogue_medicines(q: str=Query(default=""), limit: int=Query(default=50,ge=1,le=200), db: Session=Depends(get_db)):
    term=f"%{q.strip().lower()}%"
    stmt=select(CatalogueMedicine).where(or_(q.strip()=="",func.lower(CatalogueMedicine.display_name).like(term),func.lower(CatalogueMedicine.generic_name).like(term),func.lower(CatalogueMedicine.composition).like(term))).order_by(CatalogueMedicine.display_name).limit(limit)
    rows=db.scalars(stmt).all()
    return {"count":len(rows),"results":[medicine_dict(r) for r in rows],"notice":"DEMO DATA ONLY: prices and manufacturer names may be fictional; no alternative or clinical equivalence is verified."}

def medicine_dict(r):
    return {"medicine_id":r.medicine_id,"display_name":r.display_name,"generic_name":r.generic_name,"composition":r.composition,"strength":r.strength,"dosage_form":r.dosage_form,"route":r.route,"manufacturer":r.manufacturer,"demo_price_inr":r.demo_price_inr,"data_status":r.data_status}

def verified_medicine_dict(r):
    return {k:getattr(r,k) for k in ["id","product_name","composition","strength","dosage_form","pack_size","manufacturer","mrp_inr","source_name","source_url","source_checked_at","effective_date","source_record_id"]}

@app.get("/api/verified-medicines")
def list_verified_medicines(q: str = Query(default="", max_length=150), db: Session = Depends(get_db)):
    term=f"%{q.strip().lower()}%"
    stmt=select(VerifiedMedicine)
    if q.strip():
        stmt=stmt.where(or_(func.lower(VerifiedMedicine.product_name).like(term),func.lower(VerifiedMedicine.composition).like(term)))
    rows=db.scalars(stmt.order_by(VerifiedMedicine.product_name).limit(100)).all()
    return {"count":len(rows),"results":[verified_medicine_dict(r) for r in rows],"notice":"Source-documented catalogue records only. A listing or MRP does not confirm local stock or clinical interchangeability."}

@app.get("/api/source-search")
def official_source_search(q: str = Query(min_length=1, max_length=150)):
    """Return official PMBI and NPPA lookup pages for manual source verification.
    These government portals are not documented public JSON APIs; never scrape
    hidden endpoints or label a result verified unless its source record is stored.
    """
    term = q.strip()
    return {
        "query": term,
        "sources": [
            {
                "name": "PMBI — Product & MRP List",
                "url": "https://janaushadhi.gov.in/product-portfolio/product-view-list",
                "purpose": "Check Jan Aushadhi product name, drug code, strength, dosage form, pack size and listed MRP.",
                "lookup_mode": "Official product list / downloadable CSV or PDF"
            },
            {
                "name": "NPPA — Pharma Sahi Daam",
                "url": "https://nppaipdms.gov.in/NPPA/PharmaSahiDaam/searchMedicine",
                "purpose": "Search brand or formulation and inspect market/MRP details and other listed brands.",
                "lookup_mode": "Official interactive search portal"
            }
        ],
        "search_term": term,
        "notice": "PMBI and NPPA expose official search/download portals; a documented public JSON API has not been confirmed. These links do not represent a live API result. Add a record to the verified catalogue only after checking the official source and exact formulation/pack."
    }


def pmbi_product_dict(row):
    return {"drug_code":row.drug_code,"generic_name":row.generic_name,"unit_size":row.unit_size,
            "mrp_inr":row.mrp_inr,"group_name":row.group_name,"source_file":row.source_file,
            "imported_at":row.imported_at,"price_basis":"PMBI listed pack MRP"}

@app.post("/api/admin/import-pmbi")
def admin_import_pmbi(file: UploadFile = File(...), _:str=Depends(require_admin), db:Session=Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400,"Upload the official PMBI CSV file.")
    raw=file.file.read()
    if len(raw)>5*1024*1024:
        raise HTTPException(413,"CSV must be smaller than 5 MB.")
    try:
        content=raw.decode("utf-8-sig")
        reader=csv.DictReader(io.StringIO(content))
        required={"Drug Code","Generic Name","Unit Size","MRP","Group Name"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise HTTPException(400,"CSV columns do not match the expected PMBI product list.")
        imported=0
        source_file=file.filename[:200]
        stamp=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
        for item in reader:
            code=(item.get("Drug Code") or "").strip()
            name=(item.get("Generic Name") or "").strip()
            if not code or not name: continue
            try: mrp=float((item.get("MRP") or "").replace(",","").strip())
            except ValueError: continue
            if mrp<=0: continue
            row=db.get(PMBIProduct,code)
            if row is None:
                row=PMBIProduct(drug_code=code,generic_name=name,unit_size=(item.get("Unit Size") or "").strip(),
                    mrp_inr=mrp,group_name=(item.get("Group Name") or "").strip(),source_file=source_file,imported_at=stamp)
                db.add(row)
            else:
                row.generic_name=name; row.unit_size=(item.get("Unit Size") or "").strip()
                row.mrp_inr=mrp; row.group_name=(item.get("Group Name") or "").strip()
                row.source_file=source_file; row.imported_at=stamp
            imported+=1
        db.commit()
        total=db.scalar(select(func.count()).select_from(PMBIProduct)) or 0
        return {"ok":True,"imported_rows":imported,"total_pmbi_products":total,"source_file":source_file,
                "imported_at":stamp,"notice":"PMBI catalogue records and listed pack MRPs imported. This does not include stock availability or branded alternatives."}
    except HTTPException:
        db.rollback(); raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(400,"Could not read PMBI CSV: "+type(exc).__name__)

@app.get("/api/pmbi-products")
def list_pmbi_products(q:str=Query(default="",max_length=150),group:str=Query(default="",max_length=150),
                       limit:int=Query(default=50,ge=1,le=200),offset:int=Query(default=0,ge=0),db:Session=Depends(get_db)):
    stmt=select(PMBIProduct)
    if q.strip():
        term="%"+q.strip().lower()+"%"
        stmt=stmt.where(or_(func.lower(PMBIProduct.generic_name).like(term),func.lower(PMBIProduct.drug_code).like(term)))
    if group.strip():
        stmt=stmt.where(func.lower(PMBIProduct.group_name).like("%"+group.strip().lower()+"%"))
    total=db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows=db.scalars(stmt.order_by(PMBIProduct.generic_name).offset(offset).limit(limit)).all()
    return {"count":total,"offset":offset,"limit":limit,"results":[pmbi_product_dict(x) for x in rows],
            "source":"PMBI product list supplied by project owner","notice":"Listed PMBI MRP only; confirm current catalogue and pack label. Does not prove stock at a Kendra."}

@app.get("/api/pmbi-products/{drug_code}/nppa-lookup")
def pmbi_nppa_lookup(drug_code:str,db:Session=Depends(get_db)):
    row=db.get(PMBIProduct,drug_code)
    if not row: raise HTTPException(404,"PMBI drug code not found.")
    return {"pmbi_product":pmbi_product_dict(row),
            "nppa_portal_url":"https://nppaipdms.gov.in/NPPA/PharmaSahiDaam/searchMedicine",
            "search_instructions":"Open Medicine Price → Formulation, enter the generic formulation, select the suggestion, then narrow by strength/dosage and search. Record only matching brand composition, strength, dosage form, pack size, manufacturer, MRP and effective/source date.",
            "matching_policy":"A brand match is not confirmed until composition, strength, dosage form/release type and pack basis are checked against the official NPPA result."}

@app.get("/api/pmbi-products/{drug_code}/brand-matches")
def pmbi_brand_matches(drug_code:str,db:Session=Depends(get_db)):
    row=db.get(PMBIProduct,drug_code)
    if not row: raise HTTPException(404,"PMBI drug code not found.")
    import re
    def tokens(value):
        words=set(re.findall(r"[a-z0-9]+", (value or "").lower()))
        return words-{"tablet","tablets","capsule","capsules","ip","usp","bp","oral","injection","injections","syrup"}
    p_tokens=tokens(row.generic_name)
    candidates=[]
    for brand in db.scalars(select(VerifiedMedicine)).all():
        b_tokens=tokens(brand.composition+" "+brand.strength)
        common=p_tokens & b_tokens
        score=(len(common)/max(1,len(p_tokens|b_tokens)))
        strength_ok=bool(set(re.findall(r"\d+(?:\.\d+)?\s?(?:mg|mcg|g|ml|iu|%)",row.generic_name.lower())) &
                         set(re.findall(r"\d+(?:\.\d+)?\s?(?:mg|mcg|g|ml|iu|%)",(brand.composition+" "+brand.strength).lower())))
        if score>=0.55 and strength_ok:
            candidates.append({"product_name":brand.product_name,"composition":brand.composition,"strength":brand.strength,
                "dosage_form":brand.dosage_form,"pack_size":brand.pack_size,"manufacturer":brand.manufacturer,
                "mrp_inr":brand.mrp_inr,"source_name":brand.source_name,"source_url":brand.source_url,
                "source_checked_at":brand.source_checked_at,"match_score":round(score,2),"match_status":"POTENTIAL_MATCH_REVIEW_REQUIRED"})
    candidates.sort(key=lambda x:x["match_score"],reverse=True)
    return {"pmbi_product":pmbi_product_dict(row),"count":len(candidates),"matches":candidates,
            "notice":"Text similarity is only a shortlist. A pharmacist/reviewer must confirm exact composition, strength, dosage form/release and pack basis. No automatic clinical-equivalence claim."}

@app.get("/api/admin/verified-medicines")
def admin_list_verified_medicines(_:str=Depends(require_admin),db:Session=Depends(get_db)):
    return {"results":[verified_medicine_dict(r) for r in db.scalars(select(VerifiedMedicine).order_by(VerifiedMedicine.product_name)).all()]}

@app.post("/api/admin/verified-medicines")
def admin_add_verified_medicine(data:VerifiedMedicineInput,_:str=Depends(require_admin),db:Session=Depends(get_db)):
    url=data.source_url.lower()
    if not ("janaushadhi.gov.in" in url or "nppa.gov.in" in url or "nppaipdms.gov.in" in url):
        raise HTTPException(400,"Use an official PMBI/Jan Aushadhi or NPPA source URL. Third-party prices cannot be marked verified in this workflow.")
    row=VerifiedMedicine(**data.model_dump()); db.add(row); db.commit(); db.refresh(row)
    return verified_medicine_dict(row)

@app.delete("/api/admin/verified-medicines/{record_id}")
def admin_delete_verified_medicine(record_id:int,_:str=Depends(require_admin),db:Session=Depends(get_db)):
    row=db.get(VerifiedMedicine,record_id)
    if not row: raise HTTPException(404,"Verified medicine record not found")
    db.delete(row); db.commit(); return {"ok":True}

@app.get("/api/kendra-search")
def kendra_search(q: str = Query(min_length=2, max_length=120)):
    """Server-side proxy for free geocoding and OpenStreetMap discovery.
    This avoids browser CORS restrictions; public services may still rate-limit.
    """
    query = q.strip()
    headers = {"User-Agent": "MedSetu-IDT-Educational-Project/1.0 (location discovery)", "Accept": "application/json"}
    coords = None
    errors = []
    # Open-Meteo is an independent free geocoder (non-commercial use, no API key).
    try:
        url = "https://geocoding-api.open-meteo.com/v1/search?count=5&language=en&format=json&name=" + quote(query)
        req = URLRequest(url, headers=headers)
        with urlopen(req, timeout=12) as response:
            data = json.loads(response.read().decode("utf-8"))
        matches = [x for x in (data.get("results") or []) if (x.get("country_code") or "").upper() == "IN"]
        if matches:
            best = next((x for x in matches if "admin1" in x and ("Uttar Pradesh" in x.get("admin1","") or "Delhi" in x.get("admin1",""))), matches[0])
            coords = (float(best["latitude"]), float(best["longitude"]))
    except Exception as exc:
        errors.append("Open-Meteo: " + type(exc).__name__)
    # Independent fallbacks if Open-Meteo has no match or is unavailable.
    if coords is None:
        try:
            url = "https://photon.komoot.io/api/?limit=1&lang=en&q=" + quote(query + ", India")
            req = URLRequest(url, headers=headers)
            with urlopen(req, timeout=12) as response:
                data = json.loads(response.read().decode("utf-8"))
            features = data.get("features") or []
            if features:
                props = features[0].get("properties") or {}
                if (props.get("countrycode") or "").upper() in ("IN", ""):
                    lon, lat = features[0]["geometry"]["coordinates"][:2]
                    coords = (float(lat), float(lon))
        except Exception as exc:
            errors.append("Photon: " + type(exc).__name__)
    if coords is None:
        try:
            url = "https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&country=India&q=" + quote(query + ", India")
            req = URLRequest(url, headers=headers)
            with urlopen(req, timeout=12) as response:
                data = json.loads(response.read().decode("utf-8"))
            if data:
                coords = (float(data[0]["lat"]), float(data[0]["lon"]))
        except Exception as exc:
            errors.append("Nominatim: " + type(exc).__name__)
    if coords is None:
        raise HTTPException(status_code=502, detail="Free location services are temporarily unavailable. Try again later or use the official PMBI locator.")
    lat, lon = coords
    overpass_query = '[out:json][timeout:20];(nwr(around:15000,' + str(lat) + ',' + str(lon) + ')["name"~"jan.? aushadhi|janaushadhi|jan aushadhi",i];nwr(around:15000,' + str(lat) + ',' + str(lon) + ')["brand"~"jan.? aushadhi|janaushadhi",i];);out center tags;'
    overpass_errors = []
    for endpoint in ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]:
        try:
            req = URLRequest(endpoint, data=overpass_query.encode("utf-8"), headers={**headers, "Content-Type": "text/plain;charset=UTF-8"}, method="POST")
            with urlopen(req, timeout=28) as response:
                result = json.loads(response.read().decode("utf-8"))
            return {"location": {"lat": lat, "lon": lon}, "elements": result.get("elements", []), "source": "OpenStreetMap", "verified": False}
        except Exception as exc:
            overpass_errors.append(type(exc).__name__)
    raise HTTPException(status_code=502, detail="Location found, but OpenStreetMap place search is temporarily busy. Please retry or use the official PMBI locator.")

@app.get("/api/kendras")
@app.get("/kendras")
@app.get("/api/locator")
def get_kendras(q: str=Query(default=""), location: str=Query(default=""), db: Session=Depends(get_db)):
    term=(q or location).strip().lower()
    stmt=select(Kendra).where(Kendra.verified.is_(True), ~func.lower(Kendra.address).like("%sample listing only%"))
    if term:
        like=f"%{term}%"; stmt=stmt.where(or_(func.lower(Kendra.name).like(like),func.lower(Kendra.address).like(like),func.lower(Kendra.pincode).like(like)))
    rows=db.scalars(stmt.order_by(Kendra.name)).all()
    return {"results":[{"name":r.name,"address":r.address,"pincode":r.pincode,"phone":r.phone,"verified":r.verified} for r in rows],"count":len(rows),"searched_location":term,"notice":"Only locally stored Kendra records are searched. No verified live PMBI directory or stock feed is connected. Confirm address, opening hours and stock before travelling."}

@app.post("/api/admin/login")
def admin_login(data: LoginRequest, response: Response, request: Request):
    u,p=admin_user(),admin_password()
    if not u or not p: raise HTTPException(status_code=503,detail="Admin credentials are not configured on the server")
    if not hmac.compare_digest(data.username,u) or not hmac.compare_digest(data.password,p):
        time.sleep(0.5); raise HTTPException(status_code=401,detail="Incorrect username or password")
    token=serializer.dumps({"u":u,"nonce":secrets.token_hex(8)})
    response.set_cookie("medsetu_admin",token,httponly=True,secure=(os.getenv("COOKIE_SECURE", "").lower()=="true") if os.getenv("COOKIE_SECURE") else request.url.scheme == "https",samesite="strict",max_age=8*60*60,path="/")
    return {"ok":True,"message":"Logged in"}
@app.post("/api/admin/logout")
def admin_logout(response: Response):
    response.delete_cookie("medsetu_admin",path="/"); return {"ok":True}
@app.get("/api/admin/me")
def admin_me(_:str=Depends(require_admin)): return {"authenticated":True}
@app.get("/api/admin/medicines")
def admin_list_medicines(_:str=Depends(require_admin),db:Session=Depends(get_db)):
    return {"results":[medicine_dict(r) for r in db.scalars(select(CatalogueMedicine).order_by(CatalogueMedicine.display_name)).all()]}
@app.post("/api/admin/medicines")
def admin_add_medicine(data:MedicineInput,_:str=Depends(require_admin),db:Session=Depends(get_db)):
    if db.get(CatalogueMedicine,data.medicine_id): raise HTTPException(409,"Medicine ID already exists")
    row=CatalogueMedicine(**data.model_dump()); db.add(row); db.commit(); return medicine_dict(row)
@app.put("/api/admin/medicines/{medicine_id}")
def admin_update_medicine(medicine_id:str,data:MedicineInput,_:str=Depends(require_admin),db:Session=Depends(get_db)):
    row=db.get(CatalogueMedicine,medicine_id)
    if not row: raise HTTPException(404,"Medicine not found")
    for k,v in data.model_dump().items(): setattr(row,k,v)
    db.commit(); return medicine_dict(row)
@app.delete("/api/admin/medicines/{medicine_id}")
def admin_delete_medicine(medicine_id:str,_:str=Depends(require_admin),db:Session=Depends(get_db)):
    row=db.get(CatalogueMedicine,medicine_id)
    if not row: raise HTTPException(404,"Medicine not found")
    db.delete(row); db.commit(); return {"ok":True}
@app.get("/api/admin/kendras")
def admin_list_kendras(_:str=Depends(require_admin),db:Session=Depends(get_db)):
    return {"results":[{"id":r.id,"name":r.name,"address":r.address,"pincode":r.pincode,"phone":r.phone,"verified":r.verified} for r in db.scalars(select(Kendra).order_by(Kendra.name)).all()]}
@app.post("/api/admin/kendras")
def admin_add_kendra(data:KendraInput,_:str=Depends(require_admin),db:Session=Depends(get_db)):
    row=Kendra(**data.model_dump()); db.add(row); db.commit(); return {"id":row.id,"name":row.name}
@app.put("/api/admin/kendras/{kendra_id}")
def admin_update_kendra(kendra_id:int,data:KendraInput,_:str=Depends(require_admin),db:Session=Depends(get_db)):
    row=db.get(Kendra,kendra_id)
    if not row: raise HTTPException(404,"Kendra not found")
    for k,v in data.model_dump().items(): setattr(row,k,v)
    db.commit(); return {"id":row.id,"name":row.name}
@app.delete("/api/admin/kendras/{kendra_id}")
def admin_delete_kendra(kendra_id:int,_:str=Depends(require_admin),db:Session=Depends(get_db)):
    row=db.get(Kendra,kendra_id)
    if not row: raise HTTPException(404,"Kendra not found")
    db.delete(row); db.commit(); return {"ok":True}

@app.post("/api/ocr")
@app.post("/ocr")
async def ocr(file:UploadFile=File(...)):
    content=await file.read()
    if not content: return {"text":"","message":"The uploaded file is empty."}
    try:
        from PIL import Image
        import pytesseract,io
        return {"text":pytesseract.image_to_string(Image.open(io.BytesIO(content))),"message":"OCR text is unverified. Review every character and medicine detail."}
    except ImportError: return {"text":"","message":"OCR dependencies are not installed. Install optional requirements and Tesseract OCR to enable image text extraction."}
    except Exception as exc: return {"text":"","message":f"OCR could not read this image: {exc}"}
