from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()

@router.get("")
@router.get("/")
async def admin_index():
    return FileResponse("app/static/index.html")

@router.get("/transactions")
def admin_transactions():
    return FileResponse("app/static/transactions.html")

@router.get("/rules")
def admin_rules():
    return FileResponse("app/static/rules.html")

@router.get("/metrics")
def admin_metrics():
    return FileResponse("app/static/metrics.html")

@router.get("/export/csv")
def export_csv(filter: str = ""):
    # Stub: Generate CSV from DB
    from io import StringIO
    import csv
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Status"])
    # Fetch from DB
    return {"content": output.getvalue()}  # In prod, use Response