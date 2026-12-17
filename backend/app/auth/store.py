from ..db.database import Base, SessionLocal, engine
from ..db.models import User


def init_db():
    Base.metadata.create_all(bind=engine)


def get_user_by_email(db, email: str):
    return db.query(User).filter(User.email == email.lower().strip()).first()
