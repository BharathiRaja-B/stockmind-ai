from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.market import Stock
from app.models.portfolio import Portfolio, PortfolioTransaction, WatchlistItem
from app.portfolio.service import _transactions, portfolio_risk, portfolio_summary, position_ledger, list_watchlist

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


class PortfolioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    base_currency: str = Field(default="INR", min_length=3, max_length=8)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return value.strip()

    @field_validator("base_currency")
    @classmethod
    def clean_currency(cls, value: str) -> str:
        return value.strip().upper()


class TransactionCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = Field(default="NSE", min_length=2, max_length=16)
    side: str
    quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    price: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    fees: Decimal = Field(default=Decimal("0"), ge=0, max_digits=20, decimal_places=8)
    executed_at: datetime
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("side")
    @classmethod
    def clean_side(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"BUY", "SELL"}:
            raise ValueError("side must be BUY or SELL")
        return normalized

    @field_validator("symbol", "exchange")
    @classmethod
    def normalize_instrument(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("executed_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class WatchlistCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = Field(default="NSE", min_length=2, max_length=16)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("symbol", "exchange")
    @classmethod
    def normalize_instrument(cls, value: str) -> str:
        return value.strip().upper()


class PortfolioUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    base_currency: str | None = Field(default=None, min_length=3, max_length=8)



def _get_portfolio(db: Session, portfolio_id: int, owner_id: int) -> Portfolio:
    portfolio = db.scalar(select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.owner_id == owner_id))
    if portfolio is None:
        raise HTTPException(404, "Portfolio not found")
    return portfolio


@router.post("", status_code=201)
def create_portfolio(payload: PortfolioCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    if not payload.name:
        raise HTTPException(422, "Portfolio name cannot be blank")
    portfolio = Portfolio(name=payload.name, base_currency=payload.base_currency, owner_id=user.id)
    db.add(portfolio)
    db.commit()
    db.refresh(portfolio)
    return portfolio_summary(db, portfolio)


@router.get("")
def get_portfolios(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    portfolios = db.scalars(select(Portfolio).where(Portfolio.owner_id == user.id).order_by(Portfolio.created_at.desc())).all()
    return [portfolio_summary(db, item) for item in portfolios]


@router.get("/{portfolio_id}")
def get_portfolio(portfolio_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    return portfolio_summary(db, _get_portfolio(db, portfolio_id, user.id))


@router.patch("/{portfolio_id}")
def update_portfolio(portfolio_id: int, payload: PortfolioUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    portfolio = _get_portfolio(db, portfolio_id, user.id)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes:
        if not changes["name"] or not changes["name"].strip():
            raise HTTPException(422, "Portfolio name cannot be blank")
        portfolio.name = changes["name"].strip()
    if "base_currency" in changes:
        portfolio.base_currency = changes["base_currency"].strip().upper()
    db.commit()
    db.refresh(portfolio)
    return portfolio_summary(db, portfolio)


@router.delete("/{portfolio_id}", status_code=204)
def delete_portfolio(portfolio_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    portfolio = _get_portfolio(db, portfolio_id, user.id)
    db.delete(portfolio)
    db.commit()


@router.post("/{portfolio_id}/transactions", status_code=201)
def add_transaction(portfolio_id: int, payload: TransactionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    _get_portfolio(db, portfolio_id, user.id)
    stock = db.scalar(select(Stock).where(Stock.symbol == payload.symbol, Stock.exchange == payload.exchange))
    if stock is None:
        raise HTTPException(404, "Instrument not found. Sync its market data before recording a transaction.")
    existing = _transactions(db, portfolio_id)
    transaction = PortfolioTransaction(
        portfolio_id=portfolio_id, stock_id=stock.id, side=payload.side,
        quantity=payload.quantity, price=payload.price, fees=payload.fees,
        executed_at=payload.executed_at, notes=payload.notes,
    )
    # Validate the complete ledger in execution-time order, not merely today's
    # remaining quantity. A backdated sale must not create a historical short.
    def chronological_key(row: PortfolioTransaction):
        stamp = row.executed_at
        stamp = stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)
        return stamp, row.id if row.id is not None else float("inf")

    try:
        position_ledger(sorted([*existing, transaction], key=chronological_key))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return {
        "id": transaction.id, "portfolio_id": portfolio_id, "symbol": stock.symbol,
        "exchange": stock.exchange, "currency": stock.currency, "side": transaction.side, "quantity": float(transaction.quantity),
        "price": float(transaction.price), "fees": float(transaction.fees),
        "executed_at": transaction.executed_at.isoformat(), "notes": transaction.notes,
    }


@router.get("/{portfolio_id}/transactions")
def get_transactions(portfolio_id: int, limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    _get_portfolio(db, portfolio_id, user.id)
    rows = db.scalars(select(PortfolioTransaction).where(PortfolioTransaction.portfolio_id == portfolio_id)
                      .order_by(PortfolioTransaction.executed_at.desc(), PortfolioTransaction.id.desc()).limit(limit)).all()
    return [{"id": row.id, "symbol": row.stock.symbol, "exchange": row.stock.exchange, "currency": row.stock.currency,
             "side": row.side, "quantity": float(row.quantity), "price": float(row.price),
             "fees": float(row.fees), "executed_at": row.executed_at.isoformat(), "notes": row.notes}
            for row in rows]


@router.get("/{portfolio_id}/risk")
def get_portfolio_risk(portfolio_id: int, lookback: int = Query(252, ge=20, le=1000), db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    return portfolio_risk(db, _get_portfolio(db, portfolio_id, user.id), lookback)


@router.get("/{portfolio_id}/watchlist")
def get_watchlist(portfolio_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    _get_portfolio(db, portfolio_id, user.id)
    return list_watchlist(db, portfolio_id)


@router.post("/{portfolio_id}/watchlist", status_code=201)
def add_watchlist_item(portfolio_id: int, payload: WatchlistCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    _get_portfolio(db, portfolio_id, user.id)
    stock = db.scalar(select(Stock).where(Stock.symbol == payload.symbol, Stock.exchange == payload.exchange))
    if stock is None:
        raise HTTPException(404, "Instrument not found. Sync market data before adding it to a watchlist.")
    item = WatchlistItem(portfolio_id=portfolio_id, stock_id=stock.id, notes=payload.notes)
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "This instrument is already in the portfolio watchlist.") from exc
    db.refresh(item)
    return {"id": item.id, "symbol": stock.symbol, "exchange": stock.exchange, "notes": item.notes,
            "added_at": item.added_at.isoformat()}


@router.delete("/{portfolio_id}/watchlist/{item_id}", status_code=204)
def remove_watchlist_item(portfolio_id: int, item_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _get_portfolio(db, portfolio_id, user.id)
    item = db.scalar(select(WatchlistItem).where(WatchlistItem.id == item_id, WatchlistItem.portfolio_id == portfolio_id))
    if item is None:
        raise HTTPException(404, "Watchlist item not found")
    db.delete(item)
    db.commit()
