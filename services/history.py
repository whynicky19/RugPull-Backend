from sqlalchemy.orm import Session
from models import ScamHistory

def find_similar(db: Session, flags: list) -> str | None:
    scams = db.query(ScamHistory).filter(
        ScamHistory.rugpulled == True
    ).all()

    for scam in scams:
        if scam.flags:
            scam_flags = scam.flags.split(",")
            matches = len(set(flags) & set(scam_flags))
            if matches >= 2:
                return f"Похож на {scam.name or scam.address} — подтверждённый rug pull"

    return None
