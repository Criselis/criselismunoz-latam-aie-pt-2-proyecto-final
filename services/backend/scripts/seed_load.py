"""
Load seeder for the caching analysis (CACHING_REPORT.md).

Fills a LOCAL database with a production-like volume of varied data, so the
timing middleware shows where caching actually pays off:

  - 250 training programs (inventory catalogue) and ~6,000 stock orders
  - 2,000 incidents across every category / status / origin / branch
  - 800 candidate records
  - 25 staff profiles (authors of the stock orders)

Safety: it refuses to run against anything that is not SQLite, so the shared
Supabase database can never be filled with test data by accident.

Usage (from services/backend, with throwaway databases):
    SUPABASE_DATABASE_URL=sqlite:///./load.db NEXOVA_TINYDB_PATH=./load_tinydb.json \\
        python -m scripts.seed_load
"""

import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import Session, SQLModel  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import (  # noqa: E402
    incidents_table,
    profiles_table,
    records_table,
    supabase_engine,
)
from app.models import StockEntry, StockExit, TrainingProgram  # noqa: E402

RNG = random.Random(42)  # reproducible data set
NOW = datetime.now(timezone.utc)

TOPICS = [
    ("Liderazgo", "LDR"), ("Comunicación corporativa", "COM"), ("Negociación comercial", "NEG"),
    ("Atención al cliente", "ATC"), ("Gestión del tiempo", "GTP"), ("Excel para RR. HH.", "XLS"),
    ("Selección por competencias", "SEL"), ("Onboarding de equipos", "ONB"),
    ("Prevención de riesgos", "PRL"), ("Transformación digital", "DIG"),
    ("Inteligencia emocional", "IEM"), ("Ventas consultivas", "VEN"),
    ("Gestión de conflictos", "CON"), ("Evaluación del desempeño", "EVD"),
    ("Marca empleadora", "MAR"), ("Analítica de personas", "ANA"),
    ("Feedback y coaching", "COA"), ("Diversidad e inclusión", "DEI"),
    ("Productividad remota", "REM"), ("Gestión de proyectos ágiles", "AGI"),
    ("Oratoria ejecutiva", "ORA"), ("Customer success", "CSU"),
    ("Formación de formadores", "FDF"), ("Compliance laboral", "CMP"),
    ("Bienestar laboral", "BIE"),
]
LEVELS = ["Inicial", "Intermedio", "Avanzado", "Experto", "Ejecutivo"]
FORMATS = ["presencial", "online"]
REASONS = [
    "Asignación a cliente {c} — cohorte {q}", "Reserva de plazas para {c}",
    "Taller in-company en {c}", "Convenio de formación con {c}",
]
CLIENTS = [
    "TechCorp", "RetailPlus", "Banco Atlántico", "LogiSur", "Clínicas Vida", "Grupo Hostel",
    "Seguros Norte", "EduNova", "AgroValle", "Energía Clara", "Moda Urbana", "FinData",
]
FIRST = ["Lucía", "Diego", "Sara", "Pablo", "Elena", "Marco", "Carmen", "Javier", "Ana", "Luis",
         "Marta", "Andrés", "Paula", "Sergio", "Laura", "Hugo", "Irene", "Álvaro", "Nuria", "Raúl"]
LAST = ["Fernández", "Martín", "Gómez", "Ruiz", "Torres", "Díaz", "López", "Navarro", "Sánchez",
        "Romero", "Herrera", "Molina", "Castro", "Ortega", "Vidal", "Peña", "Rubio", "Serrano"]
POSITIONS = ["Account Manager B2B", "SDR Tecnología", "Head of Customer Support",
             "Consultor de Selección", "Formadora de Liderazgo", "Analista de Datos RR. HH.",
             "Customer Success Lead", "Agente de Soporte N2", "Técnico de Nóminas",
             "HR Business Partner", "Recruiter IT", "Coordinadora de Formación"]

INCIDENT_CATEGORIES = [
    "recruitment_operations", "corporate_training", "customer_support",
    "sales_business_development", "marketing_communications", "human_resources",
    "technology_infrastructure", "executive_management",
]
INCIDENT_STATUSES = ["open", "in_progress", "resolved", "discarded"]
INCIDENT_ORIGINS = ["customer", "branch", "internal"]
INCIDENT_BRANCHES = ["central", "valencia", "miami"]
INCIDENT_TITLES = [
    "Retraso en la entrega de la terna de candidatos", "Error en la factura de {c}",
    "Formador no disponible para la sesión de {c}", "Caída del portal de candidatos",
    "Queja por tiempo de respuesta del soporte", "Datos de contacto desactualizados en el CRM",
    "Solicitud de reprogramación de taller", "Incidencia de acceso al LMS",
    "Material del curso incompleto", "Contrato pendiente de firma con {c}",
]


def _ts(days_back: int) -> datetime:
    return NOW - timedelta(days=RNG.randint(0, days_back), minutes=RNG.randint(0, 1439))


def seed_profiles() -> list[str]:
    ids = []
    docs = []
    for _ in range(25):
        user_id = str(uuid4())
        ids.append(user_id)
        stamp = _ts(400).isoformat()
        docs.append({
            "id": str(uuid4()), "user_id": user_id,
            "name": f"{RNG.choice(FIRST)} {RNG.choice(LAST)}",
            "phone": None, "address": None, "created_at": stamp, "updated_at": stamp,
        })
    profiles_table.insert_multiple(docs)
    return ids


def seed_inventory(author_ids: list[str]) -> tuple[int, int]:
    SQLModel.metadata.create_all(supabase_engine)
    programs, entries, exits = [], [], []
    for topic, code in TOPICS:
        for i, level in enumerate(LEVELS):
            for fmt in FORMATS:
                created = _ts(500)
                programs.append(TrainingProgram(
                    name=f"{topic} — {level} ({fmt})",
                    sku=f"NEX-{code}-{level[:3].upper()}-{fmt[:2].upper()}",
                    description=f"Programa {level.lower()} de {topic.lower()} en formato {fmt}.",
                    duration_hours=RNG.choice([8, 12, 16, 24, 40]) * (i + 1) // 2 or 8,
                    price=round(RNG.uniform(300, 4500), 2),
                    max_participants=RNG.choice([0, 12, 15, 20, 25, 30]),
                    is_active=RNG.random() > 0.05,
                    created_at=created, updated_at=created,
                ))
    for program in programs:
        stock = 0
        for _ in range(RNG.randint(10, 16)):
            qty = RNG.randint(5, 40)
            stock += qty
            entries.append(StockEntry(
                training_program_id=program.id, quantity=qty, created_at=_ts(365),
                user_uuid=RNG.choice(author_ids), notes=RNG.choice([None, "Nueva convocatoria", "Ampliación de plazas"]),
            ))
        for _ in range(RNG.randint(6, 12)):
            qty = RNG.randint(1, 15)
            if qty > stock:
                break
            stock -= qty
            client = RNG.choice(CLIENTS)
            exits.append(StockExit(
                training_program_id=program.id, quantity=qty, created_at=_ts(365),
                user_uuid=RNG.choice(author_ids),
                reason=RNG.choice(REASONS).format(c=client, q=f"Q{RNG.randint(1, 4)}"),
                notes=None,
            ))
    with Session(supabase_engine) as session:
        session.add_all(programs)
        session.commit()
        session.add_all(entries + exits)
        session.commit()
    return len(programs), len(entries) + len(exits)


def seed_incidents() -> int:
    docs = []
    for _ in range(2000):
        created = _ts(365)
        updated = created + timedelta(hours=RNG.randint(0, 240))
        docs.append({
            "id": str(uuid4()),
            "title": RNG.choice(INCIDENT_TITLES).format(c=RNG.choice(CLIENTS)),
            "description": "Incidencia registrada por el equipo para su seguimiento y resolución.",
            "category": RNG.choice(INCIDENT_CATEGORIES),
            "status": RNG.choices(INCIDENT_STATUSES, weights=[3, 2, 4, 1])[0],
            "origin": RNG.choice(INCIDENT_ORIGINS),
            "branch": RNG.choice(INCIDENT_BRANCHES),
            "created_at": created.replace(tzinfo=None).isoformat(),
            "updated_at": updated.replace(tzinfo=None).isoformat(),
        })
    incidents_table.insert_multiple(docs)
    return len(docs)


def seed_records(author_ids: list[str]) -> int:
    statuses = ["received", "in_progress", "selected", "discarded"]
    stages = ["pending", "review", "personal_interview", "technical_interview", "offer_presented"]
    docs = []
    for n in range(800):
        name = f"{RNG.choice(FIRST)} {RNG.choice(LAST)} {RNG.choice(LAST)}"
        applied = _ts(300).replace(tzinfo=None)
        docs.append({
            "id": str(uuid4()), "full_name": name,
            "email": f"candidato{n}@example.com", "phone": f"+34 6{RNG.randint(10000000, 99999999)}",
            "position": RNG.choice(POSITIONS), "linkedin_url": None, "cv_url": None,
            "status": RNG.choice(statuses), "stage": RNG.choice(stages),
            "experience_years": RNG.randint(0, 20), "notes_count": 0,
            "user_uuid": RNG.choice(author_ids),
            "applied_at": applied.isoformat(),
            "updated_at": (applied + timedelta(days=RNG.randint(0, 30))).isoformat(),
        })
    records_table.insert_multiple(docs)
    return len(docs)


def main() -> None:
    if not settings.SUPABASE_DATABASE_URL.startswith("sqlite"):
        sys.exit("Refusing to seed: SUPABASE_DATABASE_URL is not a local SQLite database.")
    authors = seed_profiles()
    programs, orders = seed_inventory(authors)
    incidents = seed_incidents()
    records = seed_records(authors)
    print(f"programs={programs} orders={orders} incidents={incidents} records={records} profiles={len(authors)}")


if __name__ == "__main__":
    main()
