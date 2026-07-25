import json

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete
from sqlalchemy.orm import Session
from fastapi import Depends

from . import evals as evals_module
from .analysis import analyze_batches, count_feedback_items
from .database import Base, engine, get_db
from .models import Analysis, Batch
from .schemas import AnalysisOut, AnalysisSummary, BatchCreate, BatchOut, EvalResult

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Voice of Customer Copilot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/batches", response_model=BatchOut)
def create_batch(batch: BatchCreate, db: Session = Depends(get_db)):
    if not batch.content.strip():
        raise HTTPException(status_code=400, detail="Batch content cannot be empty")
    db_batch = Batch(
        source_type=batch.source_type,
        content=batch.content,
        char_count=len(batch.content),
    )
    db.add(db_batch)
    db.commit()
    db.refresh(db_batch)
    return db_batch


@app.get("/api/batches", response_model=list[BatchOut])
def list_batches(db: Session = Depends(get_db)):
    return db.query(Batch).order_by(Batch.created_at.asc()).all()


@app.delete("/api/batches/{batch_id}")
def delete_batch(batch_id: int, db: Session = Depends(get_db)):
    result = db.execute(delete(Batch).where(Batch.id == batch_id))
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Batch not found")
    return {"status": "deleted", "id": batch_id}


@app.delete("/api/batches")
def clear_batches(db: Session = Depends(get_db)):
    db.execute(delete(Batch))
    db.commit()
    return {"status": "cleared"}


@app.post("/api/analyze", response_model=AnalysisOut)
def run_analyze(db: Session = Depends(get_db)):
    db_batches = db.query(Batch).order_by(Batch.created_at.asc()).all()
    if not db_batches:
        raise HTTPException(status_code=400, detail="No batches to analyze. Add at least one batch first.")

    batches = [{"source_type": b.source_type, "content": b.content} for b in db_batches]

    warnings = []
    total_items = count_feedback_items(batches)
    if total_items < 5:
        warnings.append(
            "VoC analysis works best with 20+ feedback items. Results may not be statistically meaningful."
        )
    elif total_items < 20:
        warnings.append(
            "You have fewer than 20 feedback items. Results may not be statistically meaningful."
        )

    result = analyze_batches(batches)

    db_analysis = Analysis(
        batches_snapshot=json.dumps(batches),
        output_json=json.dumps(result["output"]) if result["output"] else None,
        raw_text=result["raw_text"],
        is_malformed=result["is_malformed"],
        theme_count=len(result["output"].get("themes", [])) if result["output"] else 0,
    )
    db.add(db_analysis)
    db.commit()
    db.refresh(db_analysis)

    if result["is_malformed"]:
        warnings.append(
            "The AI response could not be parsed as valid JSON even after a retry. Showing raw response below."
        )

    return AnalysisOut(
        id=db_analysis.id,
        created_at=db_analysis.created_at,
        theme_count=db_analysis.theme_count,
        is_malformed=db_analysis.is_malformed,
        output=result["output"],
        raw_text=result["raw_text"] if result["is_malformed"] else None,
        warnings=warnings,
    )


@app.get("/api/analyses", response_model=list[AnalysisSummary])
def list_analyses(db: Session = Depends(get_db)):
    return db.query(Analysis).order_by(Analysis.created_at.desc()).all()


@app.get("/api/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: int, db: Session = Depends(get_db)):
    a = db.get(Analysis, analysis_id)
    if not a:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return AnalysisOut(
        id=a.id,
        created_at=a.created_at,
        theme_count=a.theme_count,
        is_malformed=a.is_malformed,
        output=json.loads(a.output_json) if a.output_json else None,
        raw_text=a.raw_text if a.is_malformed else None,
        warnings=[],
    )


@app.get("/api/evals/{analysis_id}", response_model=EvalResult)
def get_evals(analysis_id: int, db: Session = Depends(get_db)):
    a = db.get(Analysis, analysis_id)
    if not a:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if not a.output_json:
        raise HTTPException(status_code=400, detail="This analysis has no parsed output to evaluate (malformed JSON).")

    output = json.loads(a.output_json)
    batches = json.loads(a.batches_snapshot)
    results = evals_module.run_all_evals(output, batches)
    return EvalResult(analysis_id=analysis_id, **results)
