from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
from app.simulation import WorldEngine

router = APIRouter(prefix="/api/companies", tags=["companies"])
engine = WorldEngine()


class CompanyCreate(BaseModel):
    """Schema for creating a new company"""
    name: str = Field(min_length=1, description="Company name")
    owner_agent_id: str = Field(description="ID of the agent owner")
    cash: float = Field(default=200.0, ge=0, description="Initial cash")
    productivity: float = Field(default=1.0, ge=0, description="Productivity factor")


class CompanyUpdate(BaseModel):
    """Schema for updating a company"""
    name: Optional[str] = Field(None, min_length=1)
    cash: Optional[float] = Field(None, ge=0)
    revenue: Optional[float] = Field(None, ge=0)
    expenses: Optional[float] = Field(None, ge=0)
    productivity: Optional[float] = Field(None, ge=0)


class CompanyResponse(BaseModel):
    """Schema for company response"""
    id: str
    name: str
    owner_agent_id: str
    cash: float
    revenue: float
    expenses: float
    employees: List[str]
    productivity: float


@router.get("/", response_model=List[CompanyResponse], description="List all companies in a world")
def list_companies(world_id: str = Query(description="World ID")) -> List[dict]:
    """Get all companies for a specific world"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    companies = []
    for company in world.companies.values():
        companies.append({
            "id": company.id,
            "name": company.name,
            "owner_agent_id": company.owner_agent_id,
            "cash": round(company.cash, 2),
            "revenue": round(company.revenue, 2),
            "expenses": round(company.expenses, 2),
            "employees": company.employees,
            "productivity": round(company.productivity, 2),
        })
    return companies


@router.get("/{company_id}", response_model=CompanyResponse, description="Get a specific company")
def get_company(world_id: str = Query(description="World ID"), company_id: str = None) -> dict:
    """Get details of a specific company"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    company = world.companies.get(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    return {
        "id": company.id,
        "name": company.name,
        "owner_agent_id": company.owner_agent_id,
        "cash": round(company.cash, 2),
        "revenue": round(company.revenue, 2),
        "expenses": round(company.expenses, 2),
        "employees": company.employees,
        "productivity": round(company.productivity, 2),
    }


@router.post("/", response_model=CompanyResponse, description="Create a new company")
def create_company(world_id: str = Query(description="World ID"), payload: CompanyCreate = None) -> dict:
    """Create a new company in a world"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    try:
        engine.create_company(world_id, payload.owner_agent_id, payload.name)
        world = engine.worlds[world_id]
        company = list(world.companies.values())[-1]  # Get the last created company
        
        return {
            "id": company.id,
            "name": company.name,
            "owner_agent_id": company.owner_agent_id,
            "cash": round(company.cash, 2),
            "revenue": round(company.revenue, 2),
            "expenses": round(company.expenses, 2),
            "employees": company.employees,
            "productivity": round(company.productivity, 2),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{company_id}", response_model=CompanyResponse, description="Update a company")
def update_company(
    world_id: str = Query(description="World ID"),
    company_id: str = None,
    payload: CompanyUpdate = None
) -> dict:
    """Update a company's information"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    company = world.companies.get(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    # Update only provided fields
    if payload.name is not None:
        company.name = payload.name
    if payload.cash is not None:
        company.cash = payload.cash
    if payload.revenue is not None:
        company.revenue = payload.revenue
    if payload.expenses is not None:
        company.expenses = payload.expenses
    if payload.productivity is not None:
        company.productivity = payload.productivity
    
    return {
        "id": company.id,
        "name": company.name,
        "owner_agent_id": company.owner_agent_id,
        "cash": round(company.cash, 2),
        "revenue": round(company.revenue, 2),
        "expenses": round(company.expenses, 2),
        "employees": company.employees,
        "productivity": round(company.productivity, 2),
    }


@router.delete("/{company_id}", description="Delete a company")
def delete_company(world_id: str = Query(description="World ID"), company_id: str = None) -> dict:
    """Delete a company from a world"""
    if world_id not in engine.worlds:
        raise HTTPException(status_code=404, detail="World not found")
    
    world = engine.worlds[world_id]
    if company_id not in world.companies:
        raise HTTPException(status_code=404, detail="Company not found")
    
    company_name = world.companies[company_id].name
    del world.companies[company_id]
    
    return {"message": f"Company '{company_name}' deleted successfully", "id": company_id}
