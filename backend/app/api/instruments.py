from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy import or_, select, func
from sqlalchemy.orm import Session
import csv, io

from app.db.session import get_db
from app.models.market import Stock

router = APIRouter(prefix="/instruments", tags=["instrument-directory"])


@router.get("")
def list_instruments(
    q: str = Query("", max_length=120),
    exchange: str | None = Query(None, pattern=r"^(NSE|BSE)$"),
    sector: str | None = Query(None, max_length=120),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Search the instrument master, independent of price-data availability."""
    stmt = select(Stock)
    if q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(Stock.symbol.ilike(term), Stock.name.ilike(term), Stock.isin.ilike(term)))
    if exchange:
        stmt = stmt.where(Stock.exchange == exchange)
    if sector:
        stmt = stmt.where(Stock.sector == sector)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Stock.name, Stock.symbol).offset((page-1)*page_size).limit(page_size)).all()
    return {"items": [serialize(x) for x in rows], "total": total, "page": page, "page_size": page_size,
            "pages": (total + page_size - 1)//page_size}


@router.get("/sectors")
def instrument_sectors(exchange: str | None = Query(None, pattern=r"^(NSE|BSE)$"), db: Session = Depends(get_db)):
    stmt = select(Stock.sector).where(Stock.sector.is_not(None)).distinct().order_by(Stock.sector)
    if exchange: stmt = stmt.where(Stock.exchange == exchange)
    return [x for x in db.scalars(stmt).all() if x]


@router.get("/{instrument_id}")
def instrument_detail(instrument_id: int, db: Session = Depends(get_db)):
    item = db.get(Stock, instrument_id)
    if item is None: raise HTTPException(404, "Instrument not found")
    return serialize(item)


def serialize(x: Stock) -> dict:
    return {"id": x.id, "symbol": x.symbol, "name": x.name, "exchange": x.exchange,
            "currency": x.currency, "isin": x.isin, "sector": x.sector, "industry": x.industry,
            "security_type": x.security_type, "listing_status": x.listing_status,
            "market_data_available": bool(x.bars)}


@router.post("/import-csv")
async def import_instruments(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Import an exchange instrument-master CSV. Required columns: symbol, exchange; optional: name, isin, sector, industry, listing_status."""
    if not file.filename or not file.filename.lower().endswith('.csv'):
        raise HTTPException(415, "Upload a CSV instrument-master file")
    raw = await file.read()
    if len(raw) > 8_000_000: raise HTTPException(413, "CSV must be 8 MB or smaller")
    try:
        text = raw.decode('utf-8-sig')
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames: raise ValueError("CSV has no header")
        headers = {h.strip().lower() for h in reader.fieldnames}
        if not {'symbol','exchange'}.issubset(headers):
            raise ValueError("CSV must include symbol and exchange columns")
        created = updated = skipped = 0
        for row in reader:
            row = {(k or '').strip().lower(): (v or '').strip() for k,v in row.items()}
            symbol, exchange = row.get('symbol','').upper(), row.get('exchange','').upper()
            if not symbol or exchange not in {'NSE','BSE'}: skipped += 1; continue
            item = db.scalar(select(Stock).where(Stock.symbol == symbol, Stock.exchange == exchange))
            if item is None:
                item = Stock(symbol=symbol, exchange=exchange, currency='INR', data_provider='yahoo_finance')
                db.add(item); created += 1
            else: updated += 1
            item.name = row.get('name') or item.name
            item.isin = row.get('isin') or item.isin
            item.sector = row.get('sector') or item.sector
            item.industry = row.get('industry') or item.industry
            item.listing_status = (row.get('listing_status') or 'ACTIVE').upper()
            item.security_type = (row.get('security_type') or 'EQUITY').upper()
        db.commit()
        return {"created":created,"updated":updated,"skipped":skipped,"message":"Instrument master imported"}
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        db.rollback(); raise HTTPException(422, str(exc)) from exc
    except Exception:
        db.rollback(); raise
