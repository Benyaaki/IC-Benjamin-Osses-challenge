import asyncio
import random
from datetime import date, timedelta

from pymongo.asynchronous.database import AsyncDatabase

from app.database import close_client, ensure_indexes, get_database
from app.security import hash_password

SEED_VALUE = 2026
TOTAL_SUBCONTRACTORS = 210
TOTAL_DOCUMENTS = 5200
REVIEWER_SUBCONTRACTOR_COUNT = 60

DOCUMENT_TYPES = [
    "F30",
    "F30-1",
    "employment_contract",
    "payslip",
    "mutual_certificate",
]

COMPANY_PREFIXES = [
    "Constructora",
    "Ingeniería",
    "Montajes",
    "Servicios",
    "Estructuras",
    "Obras Civiles",
    "Instalaciones",
    "Movimientos de Tierra",
    "Proyectos",
    "Hormigones",
]

COMPANY_NAMES = [
    "Andes",
    "Cordillera",
    "Pacífico",
    "Austral",
    "Atacama",
    "Araucanía",
    "Biobío",
    "Maipo",
    "Aconcagua",
    "Patagonia",
    "Altiplano",
    "Valparaíso",
    "Metropolitana",
    "Del Sur",
    "Norte Grande",
    "San Cristóbal",
    "Santa Lucía",
    "El Roble",
    "Los Álamos",
    "Cumbres",
    "Horizonte",
    "Vértice",
    "Pilar",
    "Cimientos",
    "Acero",
]

COMPANY_SUFFIXES = ["SpA", "Ltda.", "S.A.", "EIRL"]


def compute_rut_dv(number: int) -> str:
    """Calcula el dígito verificador chileno (Módulo 11)."""
    reversed_digits = map(int, reversed(str(number)))
    factors = [2, 3, 4, 5, 6, 7]
    total = sum(d * factors[i % 6] for i, d in enumerate(reversed_digits))
    remainder = 11 - (total % 11)
    if remainder == 11:
        return "0"
    if remainder == 10:
        return "K"
    return str(remainder)


def format_rut(number: int) -> str:
    return f"{number}-{compute_rut_dv(number)}"


def build_seed_data() -> tuple[list[dict], list[dict], list[dict]]:
    rng = random.Random(SEED_VALUE)

    # 1. Subcontratistas: partimos con los 2 del archivo datos-ejemplo.json
    subcontractors: list[dict] = [
        {"id": "sub-001", "name": "Constructora Andes SpA", "rut": "76123456-0"},
        {"id": "sub-002", "name": "Montajes El Maestro Ltda.", "rut": "77654321-7"},
    ]
    used_ruts = {"76123456-0", "77654321-7"}

    for idx in range(3, TOTAL_SUBCONTRACTORS + 1):
        sub_id = f"sub-{idx:03d}"
        prefix = rng.choice(COMPANY_PREFIXES)
        core = rng.choice(COMPANY_NAMES)
        suffix = rng.choice(COMPANY_SUFFIXES)
        name = f"{prefix} {core} {idx} {suffix}"

        rut_num = 76_000_000 + idx * 13_579
        rut = format_rut(rut_num)
        while rut in used_ruts:
            rut_num += 1
            rut = format_rut(rut_num)
        used_ruts.add(rut)

        subcontractors.append({"id": sub_id, "name": name, "rut": rut})

    # 2. Documentos: partimos con los 5 de datos-ejemplo.json
    documents: list[dict] = [
        {
            "folio": 1001,
            "type": "F30",
            "due_date": "2027-01-31",
            "status": "approved",
            "subcontractor_id": "sub-001",
        },
        {
            "folio": 1002,
            "type": "F30-1",
            "due_date": "2026-10-31",
            "status": "expired",
            "subcontractor_id": "sub-002",
        },
        {
            "folio": 1003,
            "type": "employment_contract",
            "due_date": "2027-06-30",
            "status": "pending",
            "subcontractor_id": "sub-001",
        },
        {
            "folio": 1004,
            "type": "payslip",
            "due_date": "2026-12-31",
            "status": "rejected",
            "subcontractor_id": "sub-002",
        },
        {
            "folio": 1005,
            "type": "mutual_certificate",
            "due_date": "2027-03-15",
            "status": "pending",
            "subcontractor_id": "sub-001",
        },
    ]

    # Elegimos 12 subcontratistas "problemáticos" (6 dentro de la cartera del revisor y 6 fuera)
    # para que el Top 5 de vencidos/rechazados tenga una distribución realista y clara.
    high_risk_subs = {
        "sub-002", "sub-005", "sub-010", "sub-015", "sub-020", "sub-025",
        "sub-070", "sub-085", "sub-100", "sub-120", "sub-150", "sub-180",
    }

    base_date = date(2026, 12, 28)
    sub_ids = [s["id"] for s in subcontractors]

    for folio in range(1006, 1001 + TOTAL_DOCUMENTS):
        sub_id = rng.choice(sub_ids)
        doc_type = rng.choice(DOCUMENT_TYPES)

        if sub_id in high_risk_subs:
            status = rng.choices(
                ["pending", "approved", "rejected", "expired"],
                weights=[20, 20, 30, 30],
                k=1,
            )[0]
        else:
            status = rng.choices(
                ["pending", "approved", "rejected", "expired"],
                weights=[30, 46, 12, 12],
                k=1,
            )[0]

        if status == "expired":
            due = base_date - timedelta(days=rng.randint(1, 365))
        else:
            due = base_date + timedelta(days=rng.randint(5, 365))

        documents.append(
            {
                "folio": folio,
                "type": doc_type,
                "due_date": due.isoformat(),
                "status": status,
                "subcontractor_id": sub_id,
            }
        )

    # 3. Usuarios: Admin ve todo; Revisor ve una cartera determinística de 60 subcontratistas
    password_hash = hash_password("MyChallenge2026$1")
    reviewer_sub_ids = [f"sub-{i:03d}" for i in range(1, REVIEWER_SUBCONTRACTOR_COUNT + 1)]

    users = [
        {
            "email": "admin@challenge.ai",
            "name": "Administrador Trac",
            "role": "admin",
            "password_hash": password_hash,
            "assigned_subcontractor_ids": [],
        },
        {
            "email": "revisor@challenge.ai",
            "name": "Revisor de Cumplimiento",
            "role": "reviewer",
            "password_hash": password_hash,
            "assigned_subcontractor_ids": reviewer_sub_ids,
        },
    ]

    return subcontractors, documents, users


async def run_seed(db: AsyncDatabase | None = None) -> None:
    managed = db is None
    if db is None:
        db = get_database()

    try:
        await ensure_indexes(db)

        existing_docs = await db.documents.count_documents({})
        existing_subs = await db.subcontractors.count_documents({})
        existing_users = await db.users.count_documents({})

        if (
            existing_docs >= TOTAL_DOCUMENTS
            and existing_subs >= TOTAL_SUBCONTRACTORS
            and existing_users >= 2
        ):
            print(
                f"[seed] Base ya poblada ({existing_users} usuarios, "
                f"{existing_subs} subcontratistas, {existing_docs} documentos). Saltando."
            )
            return

        print("[seed] Generando datos determinísticos iniciales...")
        subcontractors, documents, users = build_seed_data()

        if existing_subs == 0:
            await db.subcontractors.insert_many(subcontractors)
        if existing_docs == 0:
            await db.documents.insert_many(documents)
        if existing_users == 0:
            await db.users.insert_many(users)

        print(
            f"[seed] Listo: {len(users)} usuarios, "
            f"{len(subcontractors)} subcontratistas, {len(documents)} documentos."
        )
    finally:
        if managed:
            await close_client()


if __name__ == "__main__":
    asyncio.run(run_seed())
