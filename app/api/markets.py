from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
from app.simulation import WorldEngine
from app.economy.markets import Order, Trade

router = APIRouter(prefix="/api/markets", tags=["markets"])
engine = WorldEngine()


class OrderRequest(BaseModel):
    """Schema for placing an order"""
    agent_id: str = Field(description="ID of the agent placing the order")
    market: str = Field(default="default", description="Market symbol")
    side: str = Field(description="Order side: 'buy' or 'sell'")
    quantity: float = Field(gt=0, description="Order quantity")
    limit_price: float = Field(gt=0, description="Limit price for the order")
    order_type: str = Field(default="limit", description="Order type: 'limit' or 'market'")


class OrderResponse(BaseModel):
    """Schema for order response"""
    agent_id: str
    market: str
    side: str
    quantity: float
    limit_price: float
    order_type: str


class TradeResponse(BaseModel):
    """Schema for trade response"""
    buyer: str
    seller: str
    price: float
    quantity: float
    fee_paid: float


class OrderBookResponse(BaseModel):
    """Schema for order book response"""
    symbol: str
    bids: List[OrderResponse]
    asks: List[OrderResponse]
    fee_rate: float


class MarketResponse(BaseModel):
    """Schema for market info response"""
    symbol: str
    current_price: float
    bid_qty: float
    ask_qty: float
    spread: float


@router.get("/", description="List all markets")
def list_markets(world_id: str = Query(description="World ID")) -> dict:
    """Get all available markets"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    markets = []
    
    if hasattr(world, 'market_system') and world.market_system:
        prices = world.market_system.tick()
        for symbol, book in world.market_system._books.items():
            bid_qty = sum(o.quantity for o in book.bids)
            ask_qty = sum(o.quantity for o in book.asks)
            best_bid = max([o.limit_price for o in book.bids], default=0)
            best_ask = min([o.limit_price for o in book.asks], default=float('inf'))
            spread = best_ask - best_bid if best_ask != float('inf') else 0
            
            markets.append({
                "symbol": symbol,
                "current_price": round(prices.get(symbol, 0), 2),
                "bid_qty": round(bid_qty, 2),
                "ask_qty": round(ask_qty, 2),
                "spread": round(spread, 2),
                "best_bid": round(best_bid, 2),
                "best_ask": round(best_ask, 2) if best_ask != float('inf') else 0,
            })
    
    return {"markets": markets, "total": len(markets)}


@router.get("/{symbol}", description="Get order book for a market")
def get_order_book(world_id: str = Query(description="World ID"), symbol: str = None) -> dict:
    """Get the order book (bids and asks) for a specific market"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    if not hasattr(world, 'market_system') or not world.market_system:
        raise HTTPException(status_code=400, detail="Market system not available")
    
    if symbol not in world.market_system._books:
        raise HTTPException(status_code=404, detail=f"Market '{symbol}' not found")
    
    book = world.market_system._books[symbol]
    
    bids = [
        {
            "agent_id": bid.agent_id,
            "market": bid.market,
            "side": bid.side,
            "quantity": round(bid.quantity, 4),
            "limit_price": round(bid.limit_price, 2),
            "order_type": bid.order_type,
        }
        for bid in sorted(book.bids, key=lambda o: o.limit_price, reverse=True)
    ]
    
    asks = [
        {
            "agent_id": ask.agent_id,
            "market": ask.market,
            "side": ask.side,
            "quantity": round(ask.quantity, 4),
            "limit_price": round(ask.limit_price, 2),
            "order_type": ask.order_type,
        }
        for ask in sorted(book.asks, key=lambda o: o.limit_price)
    ]
    
    return {
        "symbol": symbol,
        "bids": bids,
        "asks": asks,
        "fee_rate": book.fee_rate,
        "bid_depth": len(bids),
        "ask_depth": len(asks),
    }


@router.post("/{symbol}/orders", description="Place a new order")
def place_order(world_id: str = Query(description="World ID"), symbol: str = None, payload: OrderRequest = None) -> dict:
    """Place a new order on a market"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    if not hasattr(world, 'market_system') or not world.market_system:
        raise HTTPException(status_code=400, detail="Market system not available")
    
    try:
        order = Order(
            agent_id=payload.agent_id,
            market=symbol,
            side=payload.side,
            quantity=payload.quantity,
            limit_price=payload.limit_price,
            order_type=payload.order_type
        )
        
        trades = world.market_system.submit_order(order)
        
        return {
            "order": {
                "agent_id": order.agent_id,
                "market": order.market,
                "side": order.side,
                "quantity": round(order.quantity, 4),
                "limit_price": round(order.limit_price, 2),
                "order_type": order.order_type,
            },
            "trades_executed": [
                {
                    "buyer": t.buyer,
                    "seller": t.seller,
                    "price": round(t.price, 2),
                    "quantity": round(t.quantity, 4),
                    "fee_paid": round(t.fee_paid, 4),
                }
                for t in trades
            ],
            "total_trades": len(trades),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{symbol}/price", description="Get current market price")
def get_market_price(world_id: str = Query(description="World ID"), symbol: str = None) -> dict:
    """Get the current price of a market based on order book imbalance"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    if not hasattr(world, 'market_system') or not world.market_system:
        raise HTTPException(status_code=400, detail="Market system not available")
    
    prices = world.market_system.tick()
    if symbol not in prices:
        raise HTTPException(status_code=404, detail=f"Market '{symbol}' not found")
    
    book = world.market_system._books.get(symbol)
    if not book:
        raise HTTPException(status_code=404, detail=f"Market '{symbol}' not found")
    
    bid_qty = sum(o.quantity for o in book.bids)
    ask_qty = sum(o.quantity for o in book.asks)
    
    return {
        "symbol": symbol,
        "current_price": round(prices[symbol], 2),
        "bid_quantity": round(bid_qty, 2),
        "ask_quantity": round(ask_qty, 2),
        "imbalance": round(bid_qty - ask_qty, 2),
    }


@router.get("/{symbol}/trades", description="Get recent trades")
def get_recent_trades(world_id: str = Query(description="World ID"), symbol: str = None, limit: int = Query(50, le=200)) -> dict:
    """Get recent trades for a market (from world transactions)"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    
    # Filter transactions related to this market/symbol
    trades = []
    if hasattr(world, 'transactions'):
        for tx in world.transactions[-limit:]:
            if hasattr(tx, 'market') and tx.market == symbol:
                trades.append({
                    "from": tx.from_id,
                    "to": tx.to_id,
                    "amount": round(tx.amount, 4),
                    "tx_type": tx.tx_type,
                    "timestamp": tx.timestamp if hasattr(tx, 'timestamp') else None,
                })
    
    return {
        "symbol": symbol,
        "trades": trades,
        "total": len(trades),
    }


@router.post("/", description="Create a new market")
def create_market(
    world_id: str = Query(description="World ID"),
    payload: dict = None
) -> dict:
    """Create a new market with initial parameters"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    if not hasattr(world, 'market_system') or not world.market_system:
        raise HTTPException(status_code=400, detail="Market system not available")
    
    symbol = payload.get("symbol") if isinstance(payload, dict) else getattr(payload, "symbol", None)
    if not symbol:
        raise HTTPException(status_code=400, detail="Market symbol is required")
    
    if symbol in world.market_system._books:
        raise HTTPException(status_code=409, detail=f"Market '{symbol}' already exists")
    
    from app.economy.markets import OrderBook
    fee_rate = payload.get("fee_rate", 0.001) if isinstance(payload, dict) else getattr(payload, "fee_rate", 0.001)
    
    world.market_system._books[symbol] = OrderBook(symbol=symbol, fee_rate=fee_rate)
    
    return {
        "symbol": symbol,
        "fee_rate": fee_rate,
        "status": "created",
        "bids": [],
        "asks": [],
    }


@router.get("/{symbol}/stats", description="Get market statistics")
def get_market_stats(world_id: str = Query(description="World ID"), symbol: str = None) -> dict:
    """Get statistics for a market"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    if not hasattr(world, 'market_system') or not world.market_system:
        raise HTTPException(status_code=400, detail="Market system not available")
    
    if symbol not in world.market_system._books:
        raise HTTPException(status_code=404, detail=f"Market '{symbol}' not found")
    
    book = world.market_system._books[symbol]
    prices = world.market_system.tick()
    
    bid_qty = sum(o.quantity for o in book.bids)
    ask_qty = sum(o.quantity for o in book.asks)
    
    return {
        "symbol": symbol,
        "total_bids": len(book.bids),
        "total_asks": len(book.asks),
        "total_bid_quantity": round(bid_qty, 2),
        "total_ask_quantity": round(ask_qty, 2),
        "current_price": round(prices.get(symbol, 0), 2),
        "fee_rate": book.fee_rate,
        "liquidity_imbalance": round((bid_qty - ask_qty) / max(bid_qty + ask_qty, 1), 2),
    }
